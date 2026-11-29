from django.forms import ModelForm
from django import forms
from .models import Expense

class ExpenseForm(ModelForm):
	class Meta:
		model = Expense
		fields = ['category', 'store', 'amount', 'date', 'description']
		widgets = {'date': forms.DateInput(attrs={'type': 'date'})}


class ExpenseSearchForm(forms.Form):
	category = forms.ChoiceField(choices=[('', 'All Categories')] + list(Expense.Category.choices), required=False)
	start_date = forms.DateField(required=False, input_formats=['%Y-%m-%d'])
	end_date = forms.DateField(required=False, input_formats=['%Y-%m-%d'])
	min_amount = forms.DecimalField(required=False, min_value=0, max_digits=10, decimal_places=2,
		error_messages={'min_value': 'Minimum amount cannot be negative.'})
	max_amount = forms.DecimalField(required=False, min_value=0, max_digits=10, decimal_places=2,
		error_messages={'min_value': 'Maximum amount cannot be negative.'})

	def clean(self):
		data = super().clean()
		start_date = data.get('start_date')
		end_date = data.get('end_date')
		min_amount = data.get('min_amount')
		max_amount = data.get('max_amount')

		if start_date and end_date and start_date > end_date:
			raise forms.ValidationError('From Date cannot be after To Date.')

		if min_amount is not None and max_amount is not None and min_amount > max_amount:
			raise forms.ValidationError('Minimum amount cannot exceed Maximum amount.')

		return data
