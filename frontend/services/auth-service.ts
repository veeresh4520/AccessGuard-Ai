import { apiRequest } from "@/services/api-client";
import type {
  LoginInput,
  LoginResponse,
  RegisterInput,
  User,
} from "@/types/api";

export const authService = {
  register(input: RegisterInput): Promise<User> {
    return apiRequest<User>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },
  login(input: LoginInput): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },
  logout(): Promise<{ message: string }> {
    return apiRequest<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
  },
  me(): Promise<User> {
    return apiRequest<User>("/api/v1/auth/me");
  },
};
