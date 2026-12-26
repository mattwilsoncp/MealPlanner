from django.contrib.auth.views import LoginView, LogoutView, PasswordResetView
from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import CreateView

from .forms import EmailOrUsernamePasswordResetForm, LoginForm, RegistrationForm


class CustomLoginView(LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True
    form_class = LoginForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from household.models import Household

        context["households"] = Household.objects.values_list(
            "name", flat=True
        ).order_by("name")
        return context


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("login")


class CustomPasswordResetView(PasswordResetView):
    """Email a reset link to the account's own address.

    The answer is the same whether or not the account exists, and the link is
    never shown in the browser: whoever has it can set a new password.
    """

    form_class = EmailOrUsernamePasswordResetForm
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.txt"
    subject_template_name = "registration/password_reset_subject.txt"


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("home")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from household.models import Household

        context["households"] = Household.objects.values_list(
            "name", flat=True
        ).order_by("name")
        return context

    def form_valid(self, form):
        from django.contrib.auth import login
        from django.contrib.auth.backends import ModelBackend

        response = super().form_valid(form)
        login(
            self.request,
            self.object,
            backend="django.contrib.auth.backends.ModelBackend",
        )
        messages.success(self.request, "Welcome! Your account has been created.")
        return response
