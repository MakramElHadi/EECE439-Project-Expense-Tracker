from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from .forms import ExpenseForm
from .models import Expense


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ExpenseTrackerTests(TestCase):
	@classmethod
	def setUpTestData(cls):
		cls.user = get_user_model().objects.create_user(username='alice', password='Test-password-924!')
		cls.other_user = get_user_model().objects.create_user(username='bob', password='Test-password-924!')
		cls.today = timezone.localdate()

	def setUp(self):
		self.client.force_login(self.user)

	def expense(self, **values):
		data = {'user': self.user, 'category': 'Food', 'store': 'Test store', 'amount': Decimal('10.00'), 'date': self.today}
		data.update(values)
		return Expense.objects.create(**data)

	def expense_data(self, **values):
		data = {'category': 'Food', 'store': 'Test store', 'amount': '10.00', 'date': self.today.isoformat(), 'description': ''}
		data.update(values)
		return data

	def test_home_forms_start_without_errors(self):
		self.client.logout()
		response = self.client.get('/')
		self.assertEqual(response.status_code, 200)
		for name in ['LoginForm', 'RegisterForm']:
			self.assertFalse(response.context[name].is_bound)
			self.assertFalse(response.context[name].errors)

	def test_invalid_login_does_not_bind_registration_form(self):
		self.client.logout()
		response = self.client.post('/', {'login': '', 'login-username': 'alice', 'login-password': 'wrong'})
		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.context['LoginForm'].errors)
		self.assertFalse(response.context['RegisterForm'].is_bound)
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_registration_errors_and_success(self):
		self.client.logout()
		cases = [
			{'register-username': '', 'register-password1': '', 'register-password2': ''},
			{'register-username': 'alice', 'register-password1': 'Test-password-925!', 'register-password2': 'Test-password-925!'},
			{'register-username': 'new_user', 'register-password1': 'Test-password-925!', 'register-password2': 'different'},
			{'register-username': 'new_user', 'register-password1': '123', 'register-password2': '123'},
		]
		for data in cases:
			with self.subTest(data=data):
				response = self.client.post('/', {'register': '', **data})
				self.assertEqual(response.status_code, 200)
				self.assertTrue(response.context['RegisterForm'].errors)
				self.assertFalse(response.context['LoginForm'].is_bound)
				self.assertEqual(get_user_model().objects.count(), 2)
		response = self.client.post('/', {'register': '', 'register-username': 'new_user', 'register-password1': 'Test-password-925!', 'register-password2': 'Test-password-925!'})
		self.assertRedirects(response, '/dashboard/')
		self.assertEqual(get_user_model().objects.count(), 3)

	def test_post_without_form_action_does_not_create_account(self):
		self.client.logout()
		response = self.client.post('/', {'register-username': 'not_created', 'register-password1': 'Test-password-925!', 'register-password2': 'Test-password-925!'})
		self.assertEqual(response.status_code, 200)
		self.assertEqual(get_user_model().objects.count(), 2)
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_login_logout_and_authenticated_home(self):
		self.assertRedirects(self.client.get('/'), '/dashboard/')
		self.assertEqual(self.client.get('/logout/').status_code, 405)
		self.assertRedirects(self.client.post('/logout/'), '/')
		response = self.client.post('/', {'login': '', 'login-username': 'alice', 'login-password': 'Test-password-924!'})
		self.assertRedirects(response, '/dashboard/')

	def test_inactive_user_cannot_log_in(self):
		self.user.is_active = False
		self.user.save()
		self.client.logout()
		response = self.client.post('/', {'login': '', 'login-username': 'alice', 'login-password': 'Test-password-924!'})
		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.context['LoginForm'].errors)
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_private_pages_require_login(self):
		expense = self.expense()
		self.client.logout()
		paths = ['/dashboard/', '/history/', '/profile/', '/add_expense/', '/search/', '/expenses/edit/', '/expenses/delete/', f'/expenses/{expense.id}/edit/', f'/expenses/{expense.id}/delete/']
		for path in paths:
			with self.subTest(path=path):
				self.assertEqual(self.client.get(path).status_code, 302)
				self.assertEqual(self.client.post(path, self.expense_data()).status_code, 302)
		self.assertEqual(Expense.objects.count(), 1)

	def test_empty_pages(self):
		for path in ['/dashboard/', '/history/', '/profile/', '/search/', '/expenses/edit/', '/expenses/delete/']:
			with self.subTest(path=path):
				self.assertEqual(self.client.get(path).status_code, 200)
		response = self.client.get('/dashboard/')
		self.assertEqual(response.context['total_this_month'], 0)

	def test_amount_boundaries(self):
		for amount in ['0.01', '1.00', '99999999.99']:
			with self.subTest(amount=amount):
				form = ExpenseForm(self.expense_data(amount=amount))
				self.assertTrue(form.is_valid(), form.errors)
		for amount in ['', '0', '-0.01', '0.001', '100000000.00', 'abc', 'NaN', 'Infinity']:
			with self.subTest(amount=amount):
				form = ExpenseForm(self.expense_data(amount=amount))
				self.assertFalse(form.is_valid())
				self.assertIn('amount', form.errors)

	def test_invalid_expense_fields_do_not_save(self):
		cases = [{'category': 'Unknown'}, {'store': '   '}, {'store': 'x' * 101}, {'date': '2026-02-30'}, {'date': ''}, {'description': 'x' * 151}, {'amount': '-1'}]
		for values in cases:
			with self.subTest(values=values):
				response = self.client.post('/add_expense/', self.expense_data(**values))
				self.assertEqual(response.status_code, 200)
				self.assertTrue(response.context['form'].errors)
				self.assertFalse(Expense.objects.exists())

	def test_create_sets_current_user(self):
		response = self.client.post('/add_expense/', self.expense_data(amount='0.01', user=self.other_user.id))
		self.assertRedirects(response, '/dashboard/')
		expense = Expense.objects.get()
		self.assertEqual(expense.user, self.user)
		self.assertEqual(expense.amount, Decimal('0.01'))

	def test_edit_and_invalid_edit(self):
		expense = self.expense()
		path = f'/expenses/{expense.id}/edit/'
		self.assertEqual(self.client.get(path).status_code, 200)
		response = self.client.post(path, self.expense_data(amount='-1'))
		self.assertEqual(response.status_code, 200)
		expense.refresh_from_db()
		self.assertEqual(expense.amount, Decimal('10.00'))
		response = self.client.post(path, self.expense_data(amount='0.01', user=self.other_user.id))
		self.assertRedirects(response, '/expenses/edit/')
		expense.refresh_from_db()
		self.assertEqual(expense.amount, Decimal('0.01'))
		self.assertEqual(expense.user, self.user)

	def test_delete_requires_post(self):
		expense = self.expense()
		path = f'/expenses/{expense.id}/delete/'
		self.assertEqual(self.client.get(path).status_code, 200)
		self.assertTrue(Expense.objects.filter(id=expense.id).exists())
		self.assertRedirects(self.client.post(path), '/expenses/delete/')
		self.assertFalse(Expense.objects.exists())
		self.assertEqual(self.client.post(path).status_code, 404)

	def test_other_user_records_and_missing_records_are_protected(self):
		other = self.expense(user=self.other_user, store='Private other user store')
		for expense_id in [other.id, 999999, 9223372036854775808]:
			for action in ['edit', 'delete']:
				with self.subTest(expense_id=expense_id, action=action):
					path = f'/expenses/{expense_id}/{action}/'
					self.assertEqual(self.client.get(path).status_code, 404)
					self.assertEqual(self.client.post(path, self.expense_data()).status_code, 404)
		other.refresh_from_db()
		self.assertEqual(other.amount, Decimal('10.00'))
		for path in ['/dashboard/', '/history/', '/search/?category=Food', '/expenses/edit/', '/expenses/delete/']:
			with self.subTest(path=path):
				self.assertNotContains(self.client.get(path), 'Private other user store')

	def test_dashboard_totals_and_date_boundaries(self):
		today = self.expense(amount=Decimal('1.25'))
		recent = self.expense(date=self.today - timedelta(days=13), amount=Decimal('2.50'))
		self.expense(date=self.today - timedelta(days=14), amount=Decimal('3.75'))
		self.expense(date=self.today + timedelta(days=1), amount=Decimal('5.00'))
		self.expense(user=self.other_user, amount=Decimal('100.00'))
		response = self.client.get('/dashboard/')
		self.assertEqual(set(e.id for e in response.context['recent_expenses']), {today.id, recent.id})
		self.assertEqual(list(response.context['spending_by_category']), [{'category': 'Food', 'total': Decimal('12.50')}])
		monthly = sum(e.amount for e in Expense.objects.filter(user=self.user) if e.date.year == self.today.year and e.date.month == self.today.month)
		self.assertEqual(response.context['total_this_month'], monthly)

	def test_search_initial_empty_and_submitted_blank_filters(self):
		expense = self.expense()
		self.assertFalse(self.client.get('/search/').context['expenses'].exists())
		response = self.client.get('/search/', {'category': '', 'start_date': '', 'end_date': '', 'min_amount': '', 'max_amount': ''})
		self.assertEqual(list(response.context['expenses']), [expense])

	def test_search_invalid_values_never_crash(self):
		self.expense()
		cases = [
			{'min_amount': 'abc'}, {'max_amount': 'abc'}, {'min_amount': 'NaN'}, {'max_amount': 'NaN'},
			{'min_amount': 'Infinity'}, {'max_amount': '-Infinity'}, {'min_amount': '1e1000000'},
			{'min_amount': '-1'}, {'max_amount': '-1'}, {'min_amount': '0.001'},
			{'start_date': 'not-a-date'}, {'end_date': '2026-02-30'}, {'start_date': '0000-01-01'},
			{'category': 'Unknown'}, {'start_date': '2026-11-30', 'end_date': '2026-11-01'},
			{'min_amount': '20.00', 'max_amount': '10.00'},
		]
		for values in cases:
			with self.subTest(values=values):
				response = self.client.get('/search/', values)
				self.assertEqual(response.status_code, 200)
				self.assertTrue(response.context['error'])
				self.assertFalse(response.context['expenses'].exists())

	def test_search_valid_filters_and_inclusive_boundaries(self):
		match = self.expense(amount=Decimal('10.00'))
		self.expense(category='Shopping', amount=Decimal('20.00'), date=self.today - timedelta(days=1))
		cases = [
			({'category': 'Food'}, [match]),
			({'min_amount': '10.00', 'max_amount': '10.00'}, [match]),
			({'start_date': self.today.isoformat(), 'end_date': self.today.isoformat()}, [match]),
			({'max_amount': '0'}, []),
			({'min_amount': '0', 'max_amount': '0'}, []),
			({'min_amount': '21'}, []),
			({'end_date': (self.today - timedelta(days=2)).isoformat()}, []),
			({'start_date': (self.today + timedelta(days=1)).isoformat()}, []),
		]
		for values, expected in cases:
			with self.subTest(values=values):
				response = self.client.get('/search/', values)
				self.assertIsNone(response.context['error'])
				self.assertEqual(list(response.context['expenses']), expected)

	def test_picker_filtering(self):
		match = self.expense(store='Match store')
		self.expense(store='Different store', category='Shopping')
		for path in ['/expenses/edit/', '/expenses/delete/']:
			with self.subTest(path=path):
				response = self.client.get(path, {'q': '  MATCH  ', 'category': 'Food'})
				self.assertEqual(list(response.context['expenses']), [match])
				self.assertFalse(list(self.client.get(path, {'q': 'missing'}).context['expenses']))

	def test_picker_can_reach_records_after_first_fifty(self):
		Expense.objects.bulk_create([Expense(user=self.user, category='Food', store=f'Store {i}', amount=Decimal('1.00'), date=self.today) for i in range(51)])
		for path in ['/expenses/edit/', '/expenses/delete/']:
			with self.subTest(path=path):
				first = list(self.client.get(path, {'page': '1'}).context['expenses'])
				second = list(self.client.get(path, {'page': '2'}).context['expenses'])
				self.assertEqual(len(first), 50)
				self.assertEqual(len(second), 1)
				self.assertFalse(set(e.id for e in first) & set(e.id for e in second))
				self.assertContains(self.client.get(path), 'Next')
				for page in ['abc', '0', '-1', '99999']:
					self.assertEqual(self.client.get(path, {'page': page}).status_code, 200)

	def test_picker_pagination_preserves_filters(self):
		Expense.objects.bulk_create([Expense(user=self.user, category='Food', store='Match & Co', amount=Decimal('1.00'), date=self.today) for _ in range(51)])
		self.expense(category='Shopping', store='Match & Co')
		response = self.client.get('/expenses/edit/', {'q': 'Match & Co', 'category': 'Food', 'page': '2'})
		self.assertEqual(len(list(response.context['expenses'])), 1)
		self.assertContains(response, 'q=Match%20%26%20Co')
		self.assertContains(response, 'category=Food')

	def test_expense_text_is_escaped(self):
		self.expense(store='<script>alert(1)</script>', description='<img src=x onerror=alert(1)>')
		response = self.client.get('/history/')
		self.assertNotContains(response, '<script>alert(1)</script>')
		self.assertContains(response, '&lt;script&gt;')

	def test_csrf_and_origin_checks(self):
		client = Client(enforce_csrf_checks=True)
		client.force_login(self.user)
		client.get('/add_expense/', secure=True)
		self.assertEqual(client.post('/add_expense/', self.expense_data(), secure=True).status_code, 403)
		token = client.cookies['csrftoken'].value
		data = {**self.expense_data(), 'csrfmiddlewaretoken': token}
		self.assertEqual(client.post('/add_expense/', data, secure=True, HTTP_ORIGIN='https://untrusted.example').status_code, 403)
		self.assertEqual(client.post('/add_expense/', data, secure=True, HTTP_ORIGIN='https://testserver').status_code, 302)
