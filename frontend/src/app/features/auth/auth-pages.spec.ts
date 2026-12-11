import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap, provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';
import { NotificationService } from '../../core/services/notification.service';
import { LoginComponent } from './login/login.component';
import { SignupComponent } from './signup/signup.component';

describe('Signup & Login Navigation Flow', () => {
  let authSpy: jasmine.SpyObj<AuthService>;
  let notifySpy: jasmine.SpyObj<NotificationService>;

  beforeEach(() => {
    authSpy = jasmine.createSpyObj<AuthService>('AuthService', ['login', 'signup', 'getHomeRoute']);
    notifySpy = jasmine.createSpyObj<NotificationService>('NotificationService', [
      'showSuccess',
      'showError',
      'showInfo',
    ]);
  });

  it('SignupComponent redirects to /login after registration instead of dashboard', async () => {
    authSpy.signup.and.returnValue(
      of({
        access_token: 'tok',
        token_type: 'bearer',
        user: {
          id: 2,
          full_name: 'Bob',
          email: 'bob@fta.dev',
          role: 'EMPLOYEE',
          specialty: 'Developer',
          created_at: '2026-12-11T10:00:00',
        },
      })
    );

    await TestBed.configureTestingModule({
      imports: [SignupComponent],
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: authSpy },
        { provide: NotificationService, useValue: notifySpy },
      ],
    }).compileComponents();

    const router = TestBed.inject(Router);
    spyOn(router, 'navigate');

    const fixture = TestBed.createComponent(SignupComponent);
    const comp = fixture.componentInstance;
    comp.fullName = 'Bob';
    comp.email = 'bob@fta.dev';
    comp.password = 'pass1234';
    comp.onSubmit();

    expect(authSpy.signup).toHaveBeenCalled();
    expect(notifySpy.showSuccess).toHaveBeenCalled();
    expect(router.navigate).toHaveBeenCalledWith(['/login'], {
      queryParams: { registered: '1', email: 'bob@fta.dev' },
    });
  });

  it('LoginComponent shows registration success banner, redirects valid login, and shows error on invalid credentials', async () => {
    await TestBed.configureTestingModule({
      imports: [LoginComponent],
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: authSpy },
        { provide: NotificationService, useValue: notifySpy },
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: {
              queryParamMap: convertToParamMap({ registered: '1', email: 'bob@fta.dev' }),
            },
          },
        },
      ],
    }).compileComponents();

    const router = TestBed.inject(Router);
    spyOn(router, 'navigateByUrl');

    const fixture = TestBed.createComponent(LoginComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    expect(comp.successMessage).toContain('Registration completed successfully');
    expect(comp.email).toBe('bob@fta.dev');

    // Invalid credentials
    authSpy.login.and.returnValue(
      throwError(() => ({ error: { detail: 'Invalid email or password.' } }))
    );
    comp.password = 'wrong';
    comp.onSubmit();
    expect(comp.errorMessage).toBe('Invalid email or password.');
    expect(notifySpy.showError).toHaveBeenCalled();

    // Valid login -> redirects to developer dashboard
    authSpy.login.and.returnValue(
      of({
        access_token: 'tok',
        token_type: 'bearer',
        user: {
          id: 2,
          full_name: 'Bob',
          email: 'bob@fta.dev',
          role: 'EMPLOYEE',
          specialty: 'Developer',
          created_at: '2026-12-11T10:00:00',
        },
      })
    );
    comp.password = 'pass1234';
    comp.onSubmit();
    expect(router.navigateByUrl).toHaveBeenCalledWith('/developer');
  });
});
