"""
Serializer validation tests — multi-tenant.
"""

import pytest

from inventory.serializers import CategorySerializer, StoreProductCreateUpdateSerializer
from stores.serializers import SaaSRegisterSerializer


@pytest.mark.django_db
class TestStoreProductCreateUpdateSerializer:
    def test_valid_data(self, category):
        data = {
            "name": "Test Product",
            "sku": "TEST-001",
            "cost_price": "10.00",
            "selling_price": "19.99",
            "stock_quantity": 50,
            "category": str(category.id),
        }
        serializer = StoreProductCreateUpdateSerializer(data=data)
        assert serializer.is_valid(), serializer.errors

    def test_negative_selling_price_rejected(self):
        serializer = StoreProductCreateUpdateSerializer(
            data={"name": "Bad Price", "selling_price": "-5.00", "stock_quantity": 10}
        )
        assert not serializer.is_valid()
        assert "selling_price" in serializer.errors

    def test_negative_stock_rejected(self):
        serializer = StoreProductCreateUpdateSerializer(
            data={"name": "Bad Stock", "selling_price": "5.00", "stock_quantity": -1}
        )
        assert not serializer.is_valid()
        assert "stock_quantity" in serializer.errors

    def test_name_required(self):
        serializer = StoreProductCreateUpdateSerializer(data={"selling_price": "5.00"})
        assert not serializer.is_valid()
        assert "name" in serializer.errors

    def test_id_is_returned(self, product):
        data = StoreProductCreateUpdateSerializer(product).data
        assert data["id"] == str(product.id)


@pytest.mark.django_db
class TestCategorySerializer:
    def test_valid(self):
        serializer = CategorySerializer(data={"name": "Snacks", "description": "Chips etc"})
        assert serializer.is_valid(), serializer.errors

    def test_name_required(self):
        serializer = CategorySerializer(data={"description": "No name"})
        assert not serializer.is_valid()
        assert "name" in serializer.errors


@pytest.mark.django_db
class TestSaaSRegisterSerializer:
    def _data(self, **overrides):
        data = {
            "username": "newowner",
            "email": "new@example.com",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
            "store_name": "New Shop",
        }
        data.update(overrides)
        return data

    def test_valid(self):
        serializer = SaaSRegisterSerializer(data=self._data())
        assert serializer.is_valid(), serializer.errors

    def test_password_mismatch(self):
        serializer = SaaSRegisterSerializer(data=self._data(password_confirm="Different123!"))
        assert not serializer.is_valid()
        assert "password_confirm" in serializer.errors

    def test_duplicate_username(self, user):
        serializer = SaaSRegisterSerializer(data=self._data(username="testuser"))
        assert not serializer.is_valid()
        assert "username" in serializer.errors

    def test_duplicate_email(self, user):
        serializer = SaaSRegisterSerializer(data=self._data(email="test@example.com"))
        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_weak_password(self):
        serializer = SaaSRegisterSerializer(data=self._data(password="123", password_confirm="123"))
        assert not serializer.is_valid()
        assert "password" in serializer.errors
