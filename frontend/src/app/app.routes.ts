import { Routes } from '@angular/router';
import {
  developerGuard,
  guestGuard,
  managerGuard,
} from './core/guards/auth.guard';

export const routes: Routes = [
  { path: '', redirectTo: 'login', pathMatch: 'full' },
  {
    path: 'login',
    canActivate: [guestGuard],
    loadComponent: () =>
      import('./features/auth/login/login.component').then(
        (m) => m.LoginComponent
      ),
  },
  {
    path: 'signup',
    canActivate: [guestGuard],
    loadComponent: () =>
      import('./features/auth/signup/signup.component').then(
        (m) => m.SignupComponent
      ),
  },
  {
    path: 'manager',
    canActivate: [managerGuard],
    loadComponent: () =>
      import('./features/command-center/command-center.component').then(
        (m) => m.CommandCenterComponent
      ),
  },
  {
    path: 'developer',
    canActivate: [developerGuard],
    loadComponent: () =>
      import('./features/developer-workspace/developer-workspace.component').then(
        (m) => m.DeveloperWorkspaceComponent
      ),
  },
  { path: '**', redirectTo: 'login' },
];
