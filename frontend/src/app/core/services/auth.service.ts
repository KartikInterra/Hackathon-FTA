import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';
import {
  AuthResponse,
  LoginRequest,
  SignupRequest,
  User,
} from '../models/incident.model';
import { DashboardStateService } from './dashboard-state.service';

const TOKEN_KEY = 'fta_access_token';
const USER_KEY = 'fta_current_user';

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);
  private readonly dashboardState = inject(DashboardStateService);
  private readonly apiUrl = 'http://localhost:8000/api';

  private readonly tokenSignal = signal<string | null>(this.readStoredToken());
  readonly currentUser = signal<User | null>(this.readStoredUser());

  // Always read both signals unconditionally so Angular's computed() tracks both dependencies
  readonly isAuthenticated = computed(() => {
    const token = this.tokenSignal();
    const user = this.currentUser();
    return Boolean(token) && user !== null;
  });

  readonly isManager = computed(() => this.currentUser()?.role === 'MANAGER');
  readonly isEmployee = computed(() => this.currentUser()?.role === 'EMPLOYEE');

  login(payload: LoginRequest): Observable<AuthResponse> {
    return this.http
      .post<AuthResponse>(`${this.apiUrl}/auth/login`, payload)
      .pipe(tap((res) => this.persistSession(res)));
  }

  /**
   * Registers a new account without auto-logging in; user must explicitly sign in.
   */
  signup(payload: SignupRequest): Observable<AuthResponse> {
    return this.http.post<AuthResponse>(`${this.apiUrl}/auth/signup`, payload);
  }

  logout(): void {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    this.tokenSignal.set(null);
    this.currentUser.set(null);
    this.dashboardState.clear();
    this.router.navigate(['/login']);
  }

  getHomeRoute(): string {
    return this.currentUser()?.role === 'MANAGER' ? '/manager' : '/developer';
  }

  getToken(): string | null {
    return this.tokenSignal() ?? this.readStoredToken();
  }

  private persistSession(res: AuthResponse): void {
    localStorage.setItem(TOKEN_KEY, res.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify(res.user));
    this.tokenSignal.set(res.access_token);
    this.currentUser.set(res.user);
    if (res.dashboard) {
      this.dashboardState.setDashboard(res.dashboard);
    }
  }

  private readStoredToken(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  }

  private readStoredUser(): User | null {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  }
}
