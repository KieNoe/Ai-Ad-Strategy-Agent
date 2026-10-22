import client from './client'
import type { TokenResponse } from './types'

/** POST /auth/register：注册并直接返回 JWT */
export async function register(
  username: string,
  password: string,
): Promise<TokenResponse> {
  return client.post<TokenResponse>('/auth/register', { username, password })
}

/** POST /auth/login：登录返回 JWT */
export async function login(
  username: string,
  password: string,
): Promise<TokenResponse> {
  return client.post<TokenResponse>('/auth/login', { username, password })
}
