from django import forms


class ReportForm(forms.Form):
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
    )
    only_approved = forms.BooleanField(
        required=False,
        label='Approved entries only',
    )
    include_notes = forms.BooleanField(
        required=False,
        initial=True,
        label='Include activity notes',
    )

    def __init__(self, *args, placement=None, **kwargs):
        self.placement = placement
        super().__init__(*args, **kwargs)
        if placement and not self.is_bound:
            self.fields['start_date'].initial = placement.start_date
            self.fields['end_date'].initial = placement.end_date

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_date')
        end = cleaned.get('end_date')

        if start and end and end < start:
            self.add_error('end_date', 'End date must be on or after start date.')

        if self.placement and start and end:
            if start < self.placement.start_date or end > self.placement.end_date:
                raise forms.ValidationError(
                    f'Date range must fall within your placement dates '
                    f'({self.placement.start_date} to {self.placement.end_date}).'
                )

        return cleaned
