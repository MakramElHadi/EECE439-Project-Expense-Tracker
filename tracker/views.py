from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.shortcuts import redirect, render, get_object_or_404
from django.contrib import messages
from .forms import ExpenseForm, ExpenseSearchForm
from django.core.paginator import Paginator
from .models import Expense
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from datetime import timedelta
from django.db.models import Sum, Q

@login_required
def profile(request):
    return render(request, 'profile.html')

def index(request):
	if request.user.is_authenticated:
		return redirect('dashboard')
	LoginForm = AuthenticationForm(request, prefix='login')
	RegisterForm = UserCreationForm(prefix='register')
	if request.method == 'POST':
		if 'login' in request.POST:
			LoginForm = AuthenticationForm(request, data=request.POST, prefix='login')
			if LoginForm.is_valid():
				user = LoginForm.get_user()
				login(request, user)
				return redirect('dashboard')
		elif 'register' in request.POST:
			RegisterForm = UserCreationForm(data=request.POST, prefix='register')
			if RegisterForm.is_valid():
				login(request, RegisterForm.save())
				return redirect('dashboard')
			print(RegisterForm.errors)
	return render(request, 'index.html', {'LoginForm': LoginForm, 'RegisterForm': RegisterForm})


@login_required
def history(request):
    expenses = Expense.objects.filter(user=request.user).order_by('-date', '-timestamp')
    return render(request, 'history.html', {'expenses': expenses})


@login_required
def add_expense(request):
	if request.method == 'POST':
		form = ExpenseForm(request.POST)
		if form.is_valid():
			expenseform = form.cleaned_data
			Expense.objects.create(
				user=request.user,
				category=expenseform['category'],
				store=expenseform['store'],
				amount=expenseform['amount'],
				date=expenseform['date'],
				description=expenseform['description'],
			)
			return redirect('dashboard')
	else:
		form = ExpenseForm()
	return render(request, 'add_expense.html', {'form': form})

@login_required
def expense_list(request, mode):
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '')

    expenses = Expense.objects.filter(user=request.user).order_by('-date', '-timestamp', '-id')
    if q:
        expenses = expenses.filter(Q(store__icontains=q) | Q(description__icontains=q))
    if category:
        expenses = expenses.filter(category=category)
    expenses = Paginator(expenses, 50).get_page(request.GET.get('page'))

    if mode == 'edit':
        title, action, label = 'Edit expense', 'edit_expense', 'Edit'
    else:
        title, action, label = 'Delete expense', 'delete_expense', 'Delete'
    return render(request, 'pick_expense.html', {
        'expenses': expenses, 'title': title, 'action': action, 'label': label,
        'q': q, 'category': category, 'categories': Expense.Category.choices})


@login_required
def edit_expense(request, expense_id):

	expense = get_object_or_404(Expense, id=expense_id, user=request.user)
	if request.method == 'POST':
		form = ExpenseForm(request.POST, instance=expense)
		if form.is_valid():
			form.save()
			messages.success(request, 'Expense updated.')
			return redirect('edit_list')
	else:
		form = ExpenseForm(instance=expense)
	return render(request, 'edit_expense.html', {'form': form, 'expense': expense})


@login_required
def delete_expense(request, expense_id):

	expense = get_object_or_404(Expense, id=expense_id, user=request.user)
	if request.method == 'POST':
		expense.delete()
		messages.success(request, 'Expense deleted.')
		return redirect('delete_list')
	return render(request, 'delete_expense.html', {'expense': expense})


@login_required
def dashboard(request):
	expenses = Expense.objects.filter(user=request.user).order_by('-date', '-timestamp')
	today = timezone.localdate()
	total_this_month = expenses.filter(date__year=today.year, date__month=today.month).aggregate(total=Sum('amount'))['total'] or 0
	spending_by_category = expenses.values('category').annotate(total=Sum('amount')).order_by('category')
	recent_expenses = expenses.filter(date__gte=today - timedelta(days=13), date__lte=today)
	monthly_summary = expenses.annotate(month=TruncMonth('date')).values('month').annotate(total=Sum('amount')).order_by('-month')
	return render(request, 'dashboard.html', {
		 'total_this_month': total_this_month,
		'spending_by_category': spending_by_category, 'recent_expenses': recent_expenses,
		'monthly_summary': monthly_summary, 'today': today})




@login_required

def search_expense(request):
	expense = Expense.objects.none() # this basically makes sure that once user presses the button, the initial table for results is empty
	form = ExpenseSearchForm(request.GET or None)
	error = None

	if request.GET:
		if form.is_valid():
			filters = form.cleaned_data
			expense = Expense.objects.filter(user=request.user).order_by('-date', '-timestamp')

			if filters['category']:
				expense = expense.filter(category=filters['category'])

			if filters['start_date']:
				expense = expense.filter(date__gte=filters['start_date'])

			if filters['end_date']:
				expense = expense.filter(date__lte=filters['end_date'])

			if filters['min_amount'] is not None:
				expense = expense.filter(amount__gte=filters['min_amount'])

			if filters['max_amount'] is not None:
				expense = expense.filter(amount__lte=filters['max_amount'])
		else:
			errors = list(form.errors.values())
			error = errors[0][0]

	return render(request, 'search.html', {
		'expenses': expense,
		'error': error
	})
