/**
 * API Service
 * Simple API client for backend communication
 */

import AsyncStorage from '@react-native-async-storage/async-storage';

const API_URL = process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8000';
const TOKEN_KEY = 'tradingapp.auth.token';

async function authHeaders(): Promise<Record<string, string>> {
  const token = await AsyncStorage.getItem(TOKEN_KEY);
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export const apiService = {
  async login(username: string, password: string) {
    const response = await fetch(`${API_URL}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    const payload = await response.json();
    if (payload?.token) {
      await AsyncStorage.setItem(TOKEN_KEY, payload.token);
    }
    return payload;
  },

  async getPerformance() {
    const response = await fetch(`${API_URL}/api/performance`, {
      headers: await authHeaders(),
    });
    return response.json();
  },

  async getPositions() {
    const response = await fetch(`${API_URL}/api/positions`, {
      headers: await authHeaders(),
    });
    return response.json();
  },

  async getSignals() {
    const response = await fetch(`${API_URL}/api/signals`, {
      headers: await authHeaders(),
    });
    return response.json();
  },

  async approveSignal(signalId: string) {
    const response = await fetch(`${API_URL}/api/signals/${signalId}/approve`, {
      method: 'POST',
      headers: await authHeaders(),
    });
    return response.json();
  },

  async getGoals() {
    const response = await fetch(`${API_URL}/api/strategy/goals`, {
      headers: await authHeaders(),
    });
    return response.json();
  },

  async createGoal(goal: {
    initial_investment: number;
    target_amount: number;
    timeframe_days: number;
    risk_tolerance: string;
  }) {
    const response = await fetch(`${API_URL}/api/strategy/goals`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(await authHeaders()),
      },
      body: JSON.stringify(goal),
    });
    return response.json();
  },
};
