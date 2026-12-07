"""Validate authenticated username search queries."""

from django import forms


class UsernameSearchForm(forms.Form):
    q = forms.RegexField(
        regex=r"\A[A-Za-z0-9_]{3,24}\Z",
        label="Search by username",
        max_length=24,
        required=False,
        strip=True,
        error_messages={"invalid": "Use 3–24 letters, numbers, or underscores."},
        widget=forms.TextInput(
            attrs={"type": "search", "autocomplete": "off", "autocapitalize": "none"}
        ),
    )

    def clean_q(self) -> str:
        return self.cleaned_data["q"].lower()
