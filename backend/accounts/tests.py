from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from households.models import Household, Membership
from inventory.models import Product, StorageLocation, PantryItem

User = get_user_model()


class RegisterAPITests(APITestCase):

    def setUp(self):
        self.url = reverse('register')
        self.valid_data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'K7!mR9#vL2qX'
        }
    # test parwidłowej rejestracji:
    def test_register_user_successfully(self):
        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['username'], 'testuser')
        self.assertEqual(response.data['email'], 'test@example.com')
        self.assertNotIn('password', response.data)

        user = User.objects.get(username='testuser')
        self.assertTrue(user.check_password(self.valid_data['password']))

    # nazwa usera zajeta:
    def test_register_duplicate_username(self):
        User.objects.create_user(
            username='testuser',
            password='ExistingPassword123!'
        )

        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', response.data)
        self.assertEqual(
            User.objects.filter(username='testuser').count(),
            1
        )

    def test_register_short_password(self):
        self.valid_data['password'] = 'Ab1!'

        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)
        self.assertFalse(
            User.objects.filter(username='testuser').exists()
        )

    def test_register_numeric_password(self):
        self.valid_data['password'] = '123456789012345'

        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)
        self.assertFalse(
            User.objects.filter(username='testuser').exists()
        )

    def test_register_missing_password(self):
        self.valid_data.pop('password')

        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)
        self.assertFalse(
            User.objects.filter(username='testuser').exists()
        )

    def test_register_invalid_email(self):
        self.valid_data['email'] = 'banana'

        response = self.client.post(
            self.url,
            self.valid_data,
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)
        self.assertFalse(
            User.objects.filter(username='testuser').exists()
        )

    def test_register_get_not_allowed(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED
        )

class JWTAPITests(APITestCase):

    def setUp(self):
        self.password = 'TestPassword123!'

        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password=self.password
        )

        self.login_url = reverse('token_obtain_pair')
        self.refresh_url = reverse('token_refresh')
        self.logout_url = reverse('token_blacklist')
        self.me_url = reverse('me')

    def _login(self):
        response = self.client.post(
            self.login_url,
            {
                'username': self.user.username,
                'password': self.password
            },
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        return response.data

    def test_login_successfully(self):
        response = self.client.post(
            self.login_url,
            {
                'username': self.user.username,
                'password': self.password
            },
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    # test uwierzytelniania access tokenem
    def test_access_token_authentication(self):
        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.user.id)
        self.assertEqual(response.data['username'], self.user.username)

    def test_login_invalid_password(self):
        response = self.client.post(
            self.login_url,
            {
                'username': self.user.username,
                'password': 'WrongPassword123!'
            },
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )
        self.assertNotIn('access', response.data)
        self.assertNotIn('refresh', response.data)

    def test_me_without_token(self):
        response = self.client.get(self.me_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_refresh_token_authentication(self):
        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['refresh']}"
        )

        response = self.client.get(self.me_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    # test refresh tokena
    def test_refresh_token_successfully(self):
        tokens = self._login()

        response = self.client.post(
            self.refresh_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertNotEqual(
            response.data['refresh'],
            tokens['refresh']
        )

    # ponowne uzycie starego tokena
    def test_old_refresh_token_blacklisted(self):
        tokens = self._login()

        first_response = self.client.post(
            self.refresh_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK
        )

        response = self.client.post(
            self.refresh_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_new_refresh_token_is_valid(self):
        tokens = self._login()

        first_response = self.client.post(
            self.refresh_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK
        )

        new_refresh_token = first_response.data['refresh']

        second_response = self.client.post(
            self.refresh_url,
            {'refresh': new_refresh_token},
            format='json'
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK
        )

        self.assertIn('access', second_response.data)
        self.assertIn('refresh', second_response.data)

    def test_logout_successfully(self):
        tokens = self._login()

        response = self.client.post(
            self.logout_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_refresh_after_logout(self):
        tokens = self._login()

        logout_response = self.client.post(
            self.logout_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            logout_response.status_code,
            status.HTTP_200_OK
        )

        response = self.client.post(
            self.refresh_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_access_token_after_logout(self):
        tokens = self._login()

        logout_response = self.client.post(
            self.logout_url,
            {'refresh': tokens['refresh']},
            format='json'
        )

        self.assertEqual(
            logout_response.status_code,
            status.HTTP_200_OK
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.get(self.me_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # proba pobrania profilu innego usera
    def test_me_ignores_other_user_id(self):
        other_user = User.objects.create_user(
            username='otheruser',
            password='OtherPassword123!'
        )

        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.get(
            self.me_url,
            {'id': other_user.id}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], self.user.id)
        self.assertNotEqual(response.data['id'], other_user.id)

    # proba modyfikacji profilu
    def test_me_patch_not_allowed(self):
        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.patch(
            self.me_url,
            {'username': 'changeduser'},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED
        )

        self.user.refresh_from_db()

        self.assertEqual(self.user.username, 'testuser')

    # dostep do wlasnych zapasow
    def test_jwt_access_to_own_pantry(self):
        household = Household.objects.create(
            name='My Household',
            owner=self.user
        )

        Membership.objects.create(
            user=self.user,
            household=household,
            role='owner'
        )

        product = Product.objects.create(name='Milk')

        location = StorageLocation.objects.create(
            household=household,
            name='Fridge'
        )

        item = PantryItem.objects.create(
            household=household,
            product=product,
            storage_location=location,
            quantity=2
        )

        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], item.id)

    # dostep do cudzych zapasow
    def test_jwt_cannot_access_other_pantry(self):
        other_user = User.objects.create_user(
            username='otheruser',
            password='OtherPassword123!'
        )

        household = Household.objects.create(
            name='Other Household',
            owner=other_user
        )

        Membership.objects.create(
            user=other_user,
            household=household,
            role='owner'
        )

        product = Product.objects.create(name='Milk')

        location = StorageLocation.objects.create(
            household=household,
            name='Fridge'
        )

        item = PantryItem.objects.create(
            household=household,
            product=product,
            storage_location=location,
            quantity=2
        )

        tokens = self._login()

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {tokens['access']}"
        )

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

        detail_response = self.client.get(
            f'/api/pantry-items/{item.id}/'
        )

        self.assertEqual(
            detail_response.status_code,
            status.HTTP_404_NOT_FOUND
        )