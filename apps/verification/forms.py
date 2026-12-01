from django import forms


class DecisionForm(forms.Form):
    DECISION_CHOICES = [
        ('approved', 'Approve'),
        ('rejected', 'Reject'),
    ]

    decision = forms.ChoiceField(choices=DECISION_CHOICES)
    remarks = forms.CharField(
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Optional note for approval, or required reason for rejection (min 5 characters)...',
            'class': 'form-input',
        }),
    )

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get('decision')
        remarks = (cleaned.get('remarks') or '').strip()
        cleaned['remarks'] = remarks

        if decision == 'rejected' and len(remarks) < 5:
            self.add_error(
                'remarks',
                'Please provide remarks of at least 5 characters when rejecting a time log.',
            )
        return cleaned
