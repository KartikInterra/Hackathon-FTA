import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { finalize } from 'rxjs';
import { AuthService } from '../../../core/services/auth.service';

@Component({
  selector: 'app-signup',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, ButtonModule, InputTextModule],
  templateUrl: './signup.component.html',
})
export class SignupComponent {
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);

  fullName = '';
  email = '';
  password = '';
  loading = false;
  errorMessage: string | null = null;

  onSubmit(): void {
    if (!this.fullName.trim() || !this.email.trim() || this.password.length < 4) {
      this.errorMessage =
        'Full name, valid email, and password (at least 4 characters) are required.';
      return;
    }

    this.loading = true;
    this.errorMessage = null;

    this.authService
      .signup({
        full_name: this.fullName.trim(),
        email: this.email.trim(),
        password: this.password,
      })
      .pipe(finalize(() => (this.loading = false)))
      .subscribe({
        next: (res) => {
          const target = res.user.role === 'MANAGER' ? '/manager' : '/developer';
          this.router.navigateByUrl(target);
        },
        error: (err) => {
          this.errorMessage =
            err?.error?.detail ||
            'Signup failed. Please verify your details and try again.';
        },
      });
  }
}
