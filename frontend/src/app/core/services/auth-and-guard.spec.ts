import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, UrlTree, provideRouter } from '@angular/router';
import { AuthService } from './auth.service';
import { DashboardStateService } from './dashboard-state.service';
import { authGuard, developerGuard, managerGuard } from '../guards/auth.guard';
import { AuthResponse } from '../models/incident.model';

describe('AuthService & Route Guards', () => {
  let authService: AuthService;
  let dashboardState: DashboardStateService;
  let httpMock: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
      ],
    });
    authService = TestBed.inject(AuthService);
    dashboardState = TestBed.inject(DashboardStateService);
    httpMock = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('signup does NOT authenticate or persist session', () => {
    const mockRes: AuthResponse = {
      access_token: 'tok-123',
      token_type: 'bearer',
      user: {
        id: 1,
        full_name: 'Alice',
        email: 'alice@fta.dev',
        role: 'MANAGER',
        specialty: 'Engineering Manager',
        created_at: '2026-12-11T10:00:00',
      },
    };

    let received: AuthResponse | undefined;
    authService
      .signup({ full_name: 'Alice', email: 'alice@fta.dev', password: 'pass1234' })
      .subscribe((res) => (received = res));

    const req = httpMock.expectOne('http://localhost:8000/api/auth/signup');
    req.flush(mockRes);

    expect(received?.user.email).toBe('alice@fta.dev');
    expect(authService.isAuthenticated()).toBeFalse();
    expect(authService.getToken()).toBeNull();
    expect(localStorage.getItem('fta_access_token')).toBeNull();
  });

  it('login authenticates user, preloads dashboard, and logout clears session', () => {
    const mockRes: AuthResponse = {
      access_token: 'tok-mgr',
      token_type: 'bearer',
      user: {
        id: 1,
        full_name: 'Alice',
        email: 'alice@fta.dev',
        role: 'MANAGER',
        specialty: 'Engineering Manager',
        created_at: '2026-12-11T10:00:00',
      },
      dashboard: {
        metrics: { status: 'HEALTHY', resolved_count: 3, mttr_saved_mins: 60, revenue_protected_inr: 45000 },
        incidents: [],
        jira_tickets: [],
        emails: [],
        employees: [],
        terminal_snapshot: null,
        chroma_logs: [],
      },
    };

    authService.login({ email: 'alice@fta.dev', password: 'pass1234' }).subscribe();
    httpMock.expectOne('http://localhost:8000/api/auth/login').flush(mockRes);

    expect(authService.isAuthenticated()).toBeTrue();
    expect(authService.isManager()).toBeTrue();
    expect(dashboardState.dashboard()?.metrics.resolved_count).toBe(3);

    spyOn(router, 'navigate');
    authService.logout();
    expect(authService.isAuthenticated()).toBeFalse();
    expect(dashboardState.dashboard()).toBeNull();
    expect(router.navigate).toHaveBeenCalledWith(['/login']);
  });

  it('protected guards reject unauthenticated access and redirect to /login', () => {
    const dummyRoute = {} as any;
    const dummyState = {} as any;

    TestBed.runInInjectionContext(() => {
      const a = authGuard(dummyRoute, dummyState) as UrlTree;
      const m = managerGuard(dummyRoute, dummyState) as UrlTree;
      const d = developerGuard(dummyRoute, dummyState) as UrlTree;
      expect(router.serializeUrl(a)).toBe('/login');
      expect(router.serializeUrl(m)).toBe('/login');
      expect(router.serializeUrl(d)).toBe('/login');
    });
  });
});
