"""
Strategy and Goals API endpoints
"""

from fastapi import APIRouter, Depends, HTTPException
from typing import List
import logging
import uuid

from app.auth import AuthenticatedUser, get_current_user
from app.models.schemas import (
    GoalCreate, GoalResponse, GoalUpdate, GoalProgress,
    GoalRequirements, StrategyConfig
)
from app.services.goal_calculator import GoalCalculator
from app.services.strategy_builder import strategy_builder

logger = logging.getLogger(__name__)
router = APIRouter()

goal_calculator = GoalCalculator()


def _owned_goal_or_404(goal_id: str, owner_id: str):
    goal = strategy_builder.get_goal(goal_id, owner_id)
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    return goal


@router.post("/goals", response_model=GoalResponse)
async def create_goal(goal: GoalCreate, user: AuthenticatedUser = Depends(get_current_user)):
    """Create a new trading goal"""
    try:
        # Calculate requirements
        requirements = goal_calculator.calculate_requirements(
            initial_investment=goal.initial_investment,
            target_amount=goal.target_amount,
            timeframe_days=goal.timeframe_days,
            risk_tolerance=goal.risk_tolerance.value
        )

        # Create goal (in production, save to database)
        goal_data = {
            "id": uuid.uuid4().hex,
            "owner_id": user.id,
            "initial_investment": goal.initial_investment,
            "target_amount": goal.target_amount,
            "timeframe_days": goal.timeframe_days,
            "risk_tolerance": goal.risk_tolerance.value,
            "requirements": requirements,
            "status": "active"
        }

        goal_obj = strategy_builder.create_goal(goal_data)
        return goal_obj
    except Exception as e:
        logger.error(f"Error creating goal: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/goals", response_model=List[GoalResponse])
async def get_goals(user: AuthenticatedUser = Depends(get_current_user)):
    """Get goals for the signed-in user"""
    try:
        goals = strategy_builder.get_all_goals(user.id)
        return goals
    except Exception as e:
        logger.error(f"Error getting goals: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/goals/{goal_id}", response_model=GoalResponse)
async def get_goal(goal_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Get specific goal details"""
    try:
        return _owned_goal_or_404(goal_id, user.id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting goal: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/goals/{goal_id}", response_model=GoalResponse)
async def update_goal(
    goal_id: str,
    updates: GoalUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Update a goal"""
    try:
        goal = strategy_builder.update_goal(goal_id, updates.model_dump(exclude_unset=True), user.id)
        if not goal:
            raise HTTPException(status_code=404, detail="Goal not found")
        return goal
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating goal: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/goals/{goal_id}")
async def delete_goal(goal_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Delete a goal"""
    try:
        success = strategy_builder.delete_goal(goal_id, user.id)
        if not success:
            raise HTTPException(status_code=404, detail="Goal not found")
        return {"success": True, "message": "Goal deleted"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting goal: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/goals/{goal_id}/progress", response_model=GoalProgress)
async def get_goal_progress(goal_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Get goal progress"""
    try:
        _owned_goal_or_404(goal_id, user.id)
        progress = goal_calculator.calculate_progress(goal_id)
        if not progress:
            raise HTTPException(status_code=404, detail="Goal not found")
        return progress
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting goal progress: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/goals/{goal_id}/recommendations")
async def get_goal_recommendations(goal_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Get goal-based recommendations"""
    try:
        _owned_goal_or_404(goal_id, user.id)
        recommendations = goal_calculator.get_recommendations(goal_id)
        if not recommendations:
            raise HTTPException(status_code=404, detail="Goal not found")
        return recommendations
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting recommendations: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/build", response_model=StrategyConfig)
async def build_strategy(goal_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    """Build strategy from goal"""
    try:
        strategy = strategy_builder.build_strategy_from_goal(goal_id, user.id)
        if not strategy:
            raise HTTPException(status_code=404, detail="Goal not found")
        return strategy
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error building strategy: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/active", response_model=StrategyConfig)
async def get_active_strategy(user: AuthenticatedUser = Depends(get_current_user)):
    """Get active strategy configuration"""
    try:
        strategy = strategy_builder.get_active_strategy(user.id)
        return strategy
    except Exception as e:
        logger.error(f"Error getting active strategy: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/active", response_model=StrategyConfig)
async def update_active_strategy(
    strategy: StrategyConfig,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Update active strategy"""
    try:
        updated = strategy_builder.update_active_strategy(user.id, strategy.model_dump())
        return updated
    except KeyError:
        raise HTTPException(status_code=404, detail="Goal not found")
    except Exception as e:
        logger.error(f"Error updating active strategy: {e}")
        raise HTTPException(status_code=500, detail=str(e))
