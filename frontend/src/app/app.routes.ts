import { Routes } from '@angular/router';
import {
  developerGuard,
  guestGuard,
  managerGuard,
} from './core/guards/auth.guard';
import { LoginComponent } from './features/auth/login/login.component';
import { SignupComponent } from './features/auth/signup/signup.component';
import { CommandCenterComponent } from './features/command-center/command-center.component';
import { DeveloperWorkspaceComponent } from './features/developer-workspace/developer-workspace.component';

export const routes: Routes = [
  { path: '', redirectTo: 'login', pathMatch: 'full' },
  { path: 'login', component: LoginComponent, canActivate: [guestGuard] },
  { path: 'signup', component: SignupComponent, canActivate: [guestGuard] },
  {
    path: 'manager',
    component: CommandCenterComponent,
    canActivate: [managerGuard],
  },
  {
    path: 'developer',
    component: DeveloperWorkspaceComponent,
    canActivate: [developerGuard],
  },
  { path: '**', redirectTo: 'login' },
];
