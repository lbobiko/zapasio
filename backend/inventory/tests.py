from rest_framework.test import APITestCase
from rest_framework import status

from .models import Product, StorageLocation, PantryItem
from .serializers import PantryItemSerializer
from households.models import Household, Membership

from django.contrib.auth import get_user_model
from datetime import timedelta
from django.utils import timezone

from unittest.mock import Mock, patch
from django.test import SimpleTestCase, TestCase

from .services import fetch_product_by_barcode, OpenFoodFactsError, get_product_by_barcode
import requests

class ProductAPITests(APITestCase):

    def setUp(self):
        self.product = Product.objects.create(
            name="Milk",
            brand="Mlekovita"
        )

    def test_get_products(self):
        response = self.client.get('/api/products/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            1
        )

        self.assertEqual(
            response.data[0]['name'],
            'Milk'
        )

        self.assertEqual(
            response.data[0]['brand'],
            'Mlekovita'
        )

    def test_create_product(self):
        data = {
            'name': 'Butter',
            'brand': 'Łaciate'
        }

        response = self.client.post(
            '/api/products/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            Product.objects.count(),
            2
        )

        self.assertTrue(
            Product.objects.filter(name='Butter').exists()
        )

    def test_create_product_without_name(self):
        data = {
            'brand': 'Mlekovita'
        }

        response = self.client.post(
            '/api/products/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertEqual(
            Product.objects.count(),
            1
        )

    def test_update_product_brand(self):
        data = {
            'brand': 'Łaciate'
        }

        response = self.client.patch(
            f'/api/products/{self.product.id}/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.product.refresh_from_db()

        self.assertEqual(
            self.product.brand,
            'Łaciate'
        )

        self.assertEqual(
            self.product.name,
            'Milk'
        )

    def test_delete_product(self):
        response = self.client.delete(
            f'/api/products/{self.product.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        self.assertFalse(
            Product.objects.filter(
                id=self.product.id
            ).exists()
        )


class PantryItemPermissionTests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.user1 = User.objects.create_user(
            username='user1',
            password='testpassword123'
        )

        self.user2 = User.objects.create_user(
            username='user2',
            password='testpassword123'
        )

        self.household = Household.objects.create(
            name='Test Household',
            owner=self.user1
        )

        Membership.objects.create(
            user=self.user1,
            household=self.household,
            role='owner'
        )

        self.product = Product.objects.create(
            name='Milk',
            brand='Mlekovita'
        )

        self.storage_location = StorageLocation.objects.create(
            household=self.household,
            name='Fridge'
        )

        self.pantry_item = PantryItem.objects.create(
            household=self.household,
            product=self.product,
            storage_location=self.storage_location,
            quantity=2
        )

    def test_unauthenticated_user_cannot_get_pantry_items(self):
        response = self.client.get('/api/pantry-items/')

        self.assertIn(
            response.status_code,
            [
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_403_FORBIDDEN
            ]
        )

    def test_authenticated_user_can_get_pantry_items(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            1
        )

    def test_non_member_cannot_see_pantry_items(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            0
        )

    def test_non_member_cannot_get_pantry_item_detail(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.get(
            f'/api/pantry-items/{self.pantry_item.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

    def test_owner_can_get_pantry_item_detail(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f'/api/pantry-items/{self.pantry_item.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            response.data['quantity'],
            2
        )

    def test_member_can_get_pantry_items(self):
        Membership.objects.create(
            user=self.user2,
            household=self.household,
            role='member'
        )

        self.client.force_authenticate(user=self.user2)

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            1
        )

    def test_non_member_cannot_create_pantry_item(self):
        self.client.force_authenticate(user=self.user2)

        data = {
            'household': self.household.id,
            'product': self.product.id,
            'storage_location': self.storage_location.id,
            'quantity': 5
        }

        response = self.client.post(
            '/api/pantry-items/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

        self.assertEqual(
            PantryItem.objects.count(),
            1
        )

    def test_member_can_create_pantry_item(self):
        Membership.objects.create(
            user=self.user2,
            household=self.household,
            role='member'
        )

        self.client.force_authenticate(user=self.user2)

        data = {
            'household': self.household.id,
            'product': self.product.id,
            'storage_location': self.storage_location.id,
            'quantity': 5
        }

        response = self.client.post(
            '/api/pantry-items/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            PantryItem.objects.count(),
            2
        )

    def test_non_member_cannot_update_pantry_item(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.patch(
            f'/api/pantry-items/{self.pantry_item.id}/',
            {'quantity': 10},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.pantry_item.refresh_from_db()

        self.assertEqual(
            self.pantry_item.quantity,
            2
        )

    def test_member_can_update_pantry_item(self):
        Membership.objects.create(
            user=self.user2,
            household=self.household,
            role='member'
        )

        self.client.force_authenticate(user=self.user2)

        response = self.client.patch(
            f'/api/pantry-items/{self.pantry_item.id}/',
            {'quantity': 10},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.pantry_item.refresh_from_db()

        self.assertEqual(
            self.pantry_item.quantity,
            10
        )

    def test_non_member_cannot_delete_pantry_item(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.delete(
            f'/api/pantry-items/{self.pantry_item.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            PantryItem.objects.filter(
                id=self.pantry_item.id
            ).exists()
        )

    def test_member_can_delete_pantry_item(self):
        Membership.objects.create(
            user=self.user2,
            household=self.household,
            role='member'
        )

        self.client.force_authenticate(user=self.user2)

        response = self.client.delete(
            f'/api/pantry-items/{self.pantry_item.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        self.assertFalse(
            PantryItem.objects.filter(
                id=self.pantry_item.id
            ).exists()
        )

    def test_cannot_create_pantry_item_with_foreign_storage_location(self):
        other_household = Household.objects.create(
            name='Other Household',
            owner=self.user2
        )

        other_location = StorageLocation.objects.create(
            household=other_household,
            name='Other Fridge'
        )

        self.client.force_authenticate(user=self.user1)

        data = {
            'household': self.household.id,
            'product': self.product.id,
            'storage_location': other_location.id,
            'quantity': 3
        }

        response = self.client.post(
            '/api/pantry-items/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertEqual(
            PantryItem.objects.count(),
            1
        )

    def test_cannot_update_pantry_item_with_foreign_storage_location(self):
        other_household = Household.objects.create(
            name='Other Household',
            owner=self.user2
        )

        other_location = StorageLocation.objects.create(
            household=other_household,
            name='Other Fridge'
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.patch(
            f'/api/pantry-items/{self.pantry_item.id}/',
            {'storage_location': other_location.id},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.pantry_item.refresh_from_db()

        self.assertEqual(
            self.pantry_item.storage_location_id,
            self.storage_location.id
        )

    def test_cannot_create_pantry_item_with_negative_quantity(self):
        self.client.force_authenticate(user=self.user1)

        data = {
            'household': self.household.id,
            'product': self.product.id,
            'storage_location': self.storage_location.id,
            'quantity': -5
        }

        response = self.client.post(
            '/api/pantry-items/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.assertEqual(
            PantryItem.objects.count(),
            1
        )

    # testowanie daty waznosci
    def test_expiration_status_in_api_response(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() + timedelta(days=2)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expiring_soon'
        )
    # sprawdzenie filtru fresh
    def test_filter_fresh_pantry_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() + timedelta(days=4)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=fresh'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'fresh'
        )

    def test_filter_fresh_excludes_expired_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() - timedelta(days=1)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=fresh'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_filter_expired_pantry_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() - timedelta(days=1)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=expired'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expired'
        )

    def test_filter_expiring_soon_pantry_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() + timedelta(days=3)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=expiring_soon'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expiring_soon'
        )

    def test_filter_expires_today_pantry_items(self):
        self.pantry_item.expiration_date = timezone.localdate()
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=expires_today'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expires_today'
        )

    def test_filter_no_date_pantry_items(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=no_date'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'no_date'
        )

    def test_invalid_expiration_status_returns_400(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?expiration_status=banana'
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('expiration_status', response.data)

    def test_no_expiration_filter_returns_all_items(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get('/api/pantry-items/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_expiring_endpoint_includes_expired_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() - timedelta(days=1)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expired'
        )

    def test_expiring_endpoint_includes_items_expiring_today(self):
        self.pantry_item.expiration_date = timezone.localdate()
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expires_today'
        )

    def test_expiring_endpoint_includes_items_expiring_in_three_days(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() + timedelta(days=3)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expiring_soon'
        )

    def test_expiring_endpoint_excludes_fresh_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() + timedelta(days=4)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_expiring_endpoint_excludes_items_without_date(self):
        self.pantry_item.expiration_date = None
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    # test sortowania wynikow
    def test_expiring_endpoint_orders_items_by_expiration_date(self):
        today = timezone.localdate()

        self.pantry_item.expiration_date = today + timedelta(days=2)
        self.pantry_item.save()

        expired_item = PantryItem.objects.create(
            household=self.household,
            product=self.product,
            storage_location=self.storage_location,
            quantity=1,
            expiration_date=today - timedelta(days=1)
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(response.data[0]['id'], expired_item.id)
        self.assertEqual(response.data[1]['id'], self.pantry_item.id)

    # izolacja zapasow innych gospodarstw
    def test_expiring_endpoint_excludes_other_households_items(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() - timedelta(days=1)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user2)

        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_expiring_endpoint_requires_authentication(self):
        response = self.client.get(
            '/api/pantry-items/expiring/'
        )

        self.assertEqual(response.status_code, 403)
# ---- test dla statystyk zapasow
    def test_statistics_endpoint_returns_correct_counts(self):
        today = timezone.localdate()

        expiration_dates = [
            today - timedelta(days=1),
            today,
            today + timedelta(days=3),
            today + timedelta(days=4),
            None
        ]

        for expiration_date in expiration_dates:
            PantryItem.objects.create(
                household=self.household,
                product=self.product,
                storage_location=self.storage_location,
                quantity=1,
                expiration_date=expiration_date
            )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/statistics/'
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.data['total'], 6)
        self.assertEqual(response.data['expired'], 1)
        self.assertEqual(response.data['expires_today'], 1)
        self.assertEqual(response.data['expiring_soon'], 1)
        self.assertEqual(response.data['fresh'], 1)
        self.assertEqual(response.data['no_date'], 2)

    def test_statistics_endpoint_returns_zero_for_empty_pantry(self):
        self.pantry_item.delete()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/statistics/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            'total': 0,
            'expired': 0,
            'no_date': 0,
            'expires_today': 0,
            'expiring_soon': 0,
            'fresh': 0
        })

    def test_statistics_endpoint_excludes_other_households(self):
        self.pantry_item.expiration_date = (
                timezone.localdate() - timedelta(days=1)
        )
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user2)

        response = self.client.get(
            '/api/pantry-items/statistics/'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            'total': 0,
            'expired': 0,
            'no_date': 0,
            'expires_today': 0,
            'expiring_soon': 0,
            'fresh': 0
        })

    def test_statistics_endpoint_requires_authentication(self):
        response = self.client.get(
            '/api/pantry-items/statistics/'
        )

        self.assertEqual(response.status_code, 403)

    def test_statistics_endpoint_ignores_expiration_filter(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/statistics/?expiration_status=expired'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['no_date'], 1)
        self.assertEqual(response.data['expired'], 0)

    def test_expiring_endpoint_ignores_expiration_filter(self):
        self.pantry_item.expiration_date = timezone.localdate()
        self.pantry_item.save()

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/expiring/?expiration_status=fresh'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]['expiration_status'],
            'expires_today'
        )

    def test_filter_pantry_items_by_household(self):
        second_household = Household.objects.create(
            name='Second Household',
            owner=self.user1
        )

        Membership.objects.create(
            user=self.user1,
            household=second_household,
            role='owner'
        )

        second_location = StorageLocation.objects.create(
            household=second_household,
            name='Second Fridge'
        )

        PantryItem.objects.create(
            household=second_household,
            product=self.product,
            storage_location=second_location,
            quantity=1
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f'/api/pantry-items/?household={self.household.id}'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], self.pantry_item.id)

    def test_filter_pantry_items_by_storage_location(self):
        second_location = StorageLocation.objects.create(
            household=self.household,
            name='Kitchen Cabinet'
        )

        PantryItem.objects.create(
            household=self.household,
            product=self.product,
            storage_location=second_location,
            quantity=1
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f'/api/pantry-items/?storage_location={self.storage_location.id}'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], self.pantry_item.id)

    def test_search_pantry_items_by_product_name(self):
        second_product = Product.objects.create(
            name='Bread'
        )

        PantryItem.objects.create(
            household=self.household,
            product=second_product,
            storage_location=self.storage_location,
            quantity=1
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?search=iLK'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], self.pantry_item.id)

# test łączenia filtrów
    def test_combined_pantry_item_filters(self):
        second_location = StorageLocation.objects.create(
            household=self.household,
            name='Kitchen Cabinet'
        )

        second_product = Product.objects.create(
            name='Bread'
        )

        PantryItem.objects.create(
            household=self.household,
            product=self.product,
            storage_location=second_location,
            quantity=1
        )

        PantryItem.objects.create(
            household=self.household,
            product=second_product,
            storage_location=self.storage_location,
            quantity=1
        )

        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            f'/api/pantry-items/?storage_location={self.storage_location.id}&search=milk'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], self.pantry_item.id)

    def test_invalid_household_filters_return_400(self):
        self.client.force_authenticate(user=self.user1)

        invalid_values = ['banana', '-5', '0', '', '2.5']

        for value in invalid_values:
            with self.subTest(value=value):
                response = self.client.get(
                    f'/api/pantry-items/?household={value}'
                )

                self.assertEqual(response.status_code, 400)
                self.assertIn('household', response.data)

    def test_invalid_storage_location_filters_return_400(self):
        self.client.force_authenticate(user=self.user1)

        invalid_values = ['banana', '-5', '0', '', '2.5']

        for value in invalid_values:
            with self.subTest(value=value):
                response = self.client.get(
                    f'/api/pantry-items/?storage_location={value}'
                )

                self.assertEqual(response.status_code, 400)
                self.assertIn('storage_location', response.data)

    def test_household_filter_excludes_unauthorized_items(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.get(
            f'/api/pantry-items/?household={self.household.id}'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_storage_location_filter_excludes_unauthorized_items(self):
        self.client.force_authenticate(user=self.user2)

        response = self.client.get(
            f'/api/pantry-items/?storage_location={self.storage_location.id}'
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_nonexistent_filter_ids_return_empty_list(self):
        self.client.force_authenticate(user=self.user1)

        for param in ['household', 'storage_location']:
            with self.subTest(param=param):
                response = self.client.get(
                    f'/api/pantry-items/?{param}=999999'
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data, [])

    def test_empty_search_returns_all_items(self):
        self.client.force_authenticate(user=self.user1)

        response = self.client.get(
            '/api/pantry-items/?search='
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], self.pantry_item.id)

    def test_search_handles_whitespace(self):
        self.client.force_authenticate(user=self.user1)

        for value in ['   ', '  milk  ', 'milk  ']:
            with self.subTest(value=value):
                response = self.client.get(
                    '/api/pantry-items/',
                    {'search': value}
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.data), 1)
                self.assertEqual(
                    response.data[0]['id'],
                    self.pantry_item.id
                )


# ------------- testy dla miejsc przechowywania -----------------
class StorageLocationAPITests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username='testuser',
            password='testpassword123'
        )

        self.household = Household.objects.create(
            name='Test Household',
            owner=self.user
        )

        Membership.objects.create(
            user=self.user,
            household=self.household,
            role='owner'
        )

        self.location = StorageLocation.objects.create(
            household=self.household,
            name='Fridge'
        )

    def test_member_can_get_storage_locations(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get('/api/storage-locations/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            1
        )

        self.assertEqual(
            response.data[0]['name'],
            'Fridge'
        )

    def test_non_member_cannot_see_storage_locations(self):
        User = get_user_model()

        other_user = User.objects.create_user(
            username='otheruser',
            password='testpassword123'
        )

        self.client.force_authenticate(user=other_user)

        response = self.client.get('/api/storage-locations/')

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.assertEqual(
            len(response.data),
            0
        )

    def test_cannot_delete_storage_location_with_pantry_items(self):
        product = Product.objects.create(
            name='Milk',
            brand='Mlekovita'
        )

        PantryItem.objects.create(
            household=self.household,
            product=product,
            storage_location=self.location,
            quantity=2
        )

        self.client.force_authenticate(user=self.user)

        response = self.client.delete(
            f'/api/storage-locations/{self.location.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_409_CONFLICT
        )

        self.assertTrue(
            StorageLocation.objects.filter(
                id=self.location.id
            ).exists()
        )

    def test_can_delete_empty_storage_location(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.delete(
            f'/api/storage-locations/{self.location.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT
        )

        self.assertFalse(
            StorageLocation.objects.filter(
                id=self.location.id
            ).exists()
        )

    def test_cannot_change_storage_location_household(self):
        other_household = Household.objects.create(
            name='Other Household',
            owner=self.user
        )

        Membership.objects.create(
            user=self.user,
            household=other_household,
            role='owner'
        )

        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f'/api/storage-locations/{self.location.id}/',
            {'household': other_household.id},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST
        )

        self.location.refresh_from_db()

        self.assertEqual(
            self.location.household_id,
            self.household.id
        )

    def test_member_can_create_storage_location(self):
        self.client.force_authenticate(user=self.user)

        data = {
            'household': self.household.id,
            'name': 'Kitchen Cabinet'
        }

        response = self.client.post(
            '/api/storage-locations/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )

        self.assertEqual(
            StorageLocation.objects.count(),
            2
        )

        self.assertTrue(
            StorageLocation.objects.filter(
                household=self.household,
                name='Kitchen Cabinet'
            ).exists()
        )

    def test_non_member_cannot_create_storage_location(self):
        User = get_user_model()

        other_user = User.objects.create_user(
            username='otheruser',
            password='testpassword123'
        )

        self.client.force_authenticate(user=other_user)

        data = {
            'household': self.household.id,
            'name': 'Freezer'
        }

        response = self.client.post(
            '/api/storage-locations/',
            data,
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

        self.assertEqual(
            StorageLocation.objects.count(),
            1
        )

    def test_member_can_update_storage_location(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f'/api/storage-locations/{self.location.id}/',
            {'name': 'Kitchen Fridge'},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

        self.location.refresh_from_db()

        self.assertEqual(
            self.location.name,
            'Kitchen Fridge'
        )

        self.assertEqual(
            self.location.household_id,
            self.household.id
        )

    def test_non_member_cannot_update_storage_location(self):
        User = get_user_model()

        other_user = User.objects.create_user(
            username='otheruser',
            password='testpassword123'
        )

        self.client.force_authenticate(user=other_user)

        response = self.client.patch(
            f'/api/storage-locations/{self.location.id}/',
            {'name': 'Changed Fridge'},
            format='json'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.location.refresh_from_db()

        self.assertEqual(
            self.location.name,
            'Fridge'
        )

    def test_non_member_cannot_delete_storage_location(self):
        User = get_user_model()

        other_user = User.objects.create_user(
            username='otheruser',
            password='testpassword123'
        )

        self.client.force_authenticate(user=other_user)

        response = self.client.delete(
            f'/api/storage-locations/{self.location.id}/'
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )

        self.assertTrue(
            StorageLocation.objects.filter(
                id=self.location.id
            ).exists()
        )

class PantryItemExpirationTests(APITestCase):

    def test_expired_product(self):
        item = PantryItem(
            expiration_date=timezone.localdate() - timedelta(days=1)
        )

        self.assertEqual(item.expiration_status, 'expired')

    def test_expiring_soon_product(self):
        item = PantryItem(
            expiration_date=timezone.localdate() + timedelta(days=3)
        )

        self.assertEqual(item.expiration_status, 'expiring_soon')

    def test_fresh_product(self):
        item = PantryItem(
            expiration_date=timezone.localdate() + timedelta(days=4)
        )

        self.assertEqual(item.expiration_status, 'fresh')

    def test_product_expires_today(self):
        item = PantryItem(
            expiration_date=timezone.localdate()
        )

        self.assertEqual(item.expiration_status, 'expires_today')

    def test_product_without_expiration_date(self):
        item = PantryItem(
            expiration_date=None
        )

        self.assertEqual(item.expiration_status, 'no_date')

    def test_expiration_status_in_serializer(self):
        item = PantryItem(
            expiration_date=timezone.localdate() + timedelta(days=2)
        )

        serializer = PantryItemSerializer(item)

        self.assertEqual(
            serializer.data['expiration_status'],
            'expiring_soon'
        )


# -------------- Testy Open Food Facts API --------
class OpenFoodFactsServiceTests(SimpleTestCase):

    def test_fetch_existing_product(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': 'Nutella',
                'brands': 'Ferrero'
            }
        }

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('3017620422003')

        self.assertEqual(result, {
            'barcode': '3017620422003',
            'name': 'Nutella',
            'brand': 'Ferrero'
        })

    def test_fetch_nonexistent_product(self):
        response = Mock()
        response.status_code = 404

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('5908374926156')

        self.assertIsNone(result)

    def test_fetch_product_connection_error(self):
        with patch(
                'inventory.services.requests.get',
                side_effect=requests.exceptions.ConnectionError
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_timeout(self):
        with patch(
                'inventory.services.requests.get',
                side_effect=requests.exceptions.Timeout
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_server_error(self):
        response = Mock()
        response.status_code = 500

        response.raise_for_status.side_effect = (
            requests.exceptions.HTTPError
        )

        with patch('inventory.services.requests.get',
                   return_value=response):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')
#----- sprawdzenie obsłgi wartości None z OFF jako brand
    def test_fetch_product_without_brand(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': 'Nutella',
                'brands': None
            }
        }

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('3017620422003')

        self.assertEqual(result['brand'], '')
        self.assertEqual(result['name'], 'Nutella')

    def test_fetch_product_without_name(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': None,
                'brands': 'Ferrero'
            }
        }

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('3017620422003')

        self.assertIsNone(result)
# ----- zbyt długie nazwy
    def test_fetch_product_truncates_long_fields(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': 'A' * 250,
                'brands': 'B' * 120
            }
        }

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('3017620422003')

        self.assertEqual(len(result['name']), 200)
        self.assertEqual(len(result['brand']), 100)
        self.assertEqual(result['name'], 'A' * 200)
        self.assertEqual(result['brand'], 'B' * 100)

    def test_fetch_product_strips_whitespace(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': '  Nutella  ',
                'brands': '  Ferrero  '
            }
        }

        with patch('inventory.services.requests.get',
                   return_value=response):
            result = fetch_product_by_barcode('3017620422003')

        self.assertEqual(result['name'], 'Nutella')
        self.assertEqual(result['brand'], 'Ferrero')

    def test_fetch_product_invalid_response_structure(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = ['unexpected', 'data']

        with patch(
                'inventory.services.requests.get',
                return_value=response
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_invalid_product_structure(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': None
        }

        with patch(
                'inventory.services.requests.get',
                return_value=response
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_invalid_name_type(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': 12345,
                'brands': 'Ferrero'
            }
        }

        with patch(
                'inventory.services.requests.get',
                return_value=response
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_invalid_brand_type(self):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            'product': {
                'product_name': 'Nutella',
                'brands': ['Ferrero', 'Nutella']
            }
        }

        with patch(
                'inventory.services.requests.get',
                return_value=response
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

    def test_fetch_product_invalid_json(self):
        response = Mock()
        response.status_code = 200

        response.json.side_effect = (
            requests.exceptions.JSONDecodeError(
                'Invalid JSON', '', 0
            )
        )

        with patch(
                'inventory.services.requests.get',
                return_value=response
        ):
            with self.assertRaises(OpenFoodFactsError):
                fetch_product_by_barcode('3017620422003')

class ProductLookupServiceTests(TestCase):

    def setUp(self):
        self.product = Product.objects.create(
            name='Nutella',
            barcode='3017620422003',
            brand='Ferrero'
        )

    def test_lookup_existing_local_product(self):
        with patch(
            'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            result = get_product_by_barcode('3017620422003')

        self.assertEqual(result, self.product)
        mock_fetch.assert_not_called()
# brak produktu w lokalnej bazie i znaleziono w off:
    def test_lookup_imports_new_product(self):
        barcode = '4008400402222'

        product_data = {
            'barcode': barcode,
            'name': 'Kinder Chocolate',
            'brand': 'Ferrero'
        }

        with patch(
                'inventory.services.fetch_product_by_barcode',
                return_value=product_data
        ) as mock_fetch:
            result = get_product_by_barcode(barcode)

        mock_fetch.assert_called_once_with(barcode)

        self.assertEqual(result.name, 'Kinder Chocolate')
        self.assertEqual(result.brand, 'Ferrero')
        self.assertEqual(result.barcode, barcode)

        self.assertTrue(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_nonexistent_product(self):
        barcode = '5908374926156'

        with patch(
                'inventory.services.fetch_product_by_barcode',
                return_value=None
        ) as mock_fetch:
            result = get_product_by_barcode(barcode)

        mock_fetch.assert_called_once_with(barcode)

        self.assertIsNone(result)

        self.assertFalse(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_propagates_open_food_facts_error(self):
        barcode = '5908374926156'

        with patch(
                'inventory.services.fetch_product_by_barcode',
                side_effect=OpenFoodFactsError
        ) as mock_fetch:
            with self.assertRaises(OpenFoodFactsError):
                get_product_by_barcode(barcode)

        mock_fetch.assert_called_once_with(barcode)

        self.assertFalse(
            Product.objects.filter(barcode=barcode).exists()
        )


class ProductLookupAPITests(APITestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username='testuser',
            password='testpassword123'
        )

        self.product = Product.objects.create(
            name='Nutella',
            barcode='3017620422003',
            brand='Ferrero'
        )

        self.client.force_authenticate(user=self.user)

    def test_lookup_existing_local_product(self):
        with patch(
            'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': self.product.barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], self.product.id)
        self.assertEqual(response.data['name'], 'Nutella')
        self.assertEqual(response.data['barcode'], self.product.barcode)

        mock_fetch.assert_not_called()

    def test_lookup_imports_new_product(self):
        barcode = '4008400402222'

        product_data = {
            'barcode': barcode,
            'name': 'Kinder Chocolate',
            'brand': 'Ferrero'
        }

        with patch(
                'inventory.services.fetch_product_by_barcode',
                return_value=product_data
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Kinder Chocolate')
        self.assertEqual(response.data['brand'], 'Ferrero')
        self.assertEqual(response.data['barcode'], barcode)

        mock_fetch.assert_called_once_with(barcode)

        self.assertTrue(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_nonexistent_product(self):
        barcode = '5908374926156'

        with patch(
                'inventory.services.fetch_product_by_barcode',
                return_value=None
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.data['detail'],
            'Nie znaleziono produktu.'
        )

        mock_fetch.assert_called_once_with(barcode)

        self.assertFalse(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_invalid_barcode(self):
        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': 'banana'},
                format='json'
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn('barcode', response.data)

        mock_fetch.assert_not_called()

    def test_lookup_empty_barcode(self):
        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': ''},
                format='json'
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn('barcode', response.data)

        mock_fetch.assert_not_called()

    def test_lookup_missing_barcode(self):
        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {},
                format='json'
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn('barcode', response.data)

        mock_fetch.assert_not_called()

    def test_lookup_requires_authentication(self):
        self.client.force_authenticate(user=None)

        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': '4008400402222'},
                format='json'
            )

        self.assertEqual(response.status_code, 403)

        mock_fetch.assert_not_called()

    def test_lookup_open_food_facts_unavailable(self):
        barcode = '5908374926156'

        with patch(
                'inventory.services.fetch_product_by_barcode',
                side_effect=OpenFoodFactsError
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.data['detail'],
            'Usługa Open Food Facts jest niedostępna.'
        )

        mock_fetch.assert_called_once_with(barcode)

        self.assertFalse(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_rejects_get_method(self):
        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.get(
                '/api/products/lookup/',
                {'barcode': self.product.barcode}
            )

        self.assertEqual(response.status_code, 405)

        mock_fetch.assert_not_called()
# ------ test kodu z zerem na początku
    def test_lookup_preserves_leading_zero(self):
        barcode = '012345678905'

        product_data = {
            'barcode': barcode,
            'name': 'Test Product',
            'brand': 'Test Brand'
        }

        with patch(
                'inventory.services.fetch_product_by_barcode',
                return_value=product_data
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['barcode'], barcode)

        mock_fetch.assert_called_once_with(barcode)

        self.assertTrue(
            Product.objects.filter(barcode=barcode).exists()
        )

    def test_lookup_rejects_non_ascii_digits(self):
        barcode = '１２３４５６７８９０'

        with patch(
                'inventory.services.fetch_product_by_barcode'
        ) as mock_fetch:
            response = self.client.post(
                '/api/products/lookup/',
                {'barcode': barcode},
                format='json'
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn('barcode', response.data)

        mock_fetch.assert_not_called()