"""
Tests for restocking order API endpoints.
"""
import pytest
from datetime import datetime, timedelta


class TestRestockingOrderEndpoints:
    """Test suite for restocking order creation endpoint."""

    def test_create_restocking_order_basic(self, client):
        """Test creating a basic restocking order with valid data."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 15
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert data["customer"] == "Internal Restocking"
        assert data["status"] == "Restocking"
        assert data["warehouse"] == "Mixed"
        assert data["category"] == "Mixed"

    def test_create_restocking_order_with_items(self, client):
        """Test that items array is preserved correctly in response."""
        items = [
            {"sku": "PSU-501", "name": "Power Supply Unit", "quantity": 50, "unit_price": 125.00},
            {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
        ]
        order_data = {
            "items": items,
            "budget": 10000,
            "lead_time_days": 10
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert len(data["items"]) == 2
        assert data["items"][0]["sku"] == "PSU-501"
        assert data["items"][0]["quantity"] == 50
        assert data["items"][1]["sku"] == "WDG-001"
        assert data["items"][1]["quantity"] == 100

    def test_create_restocking_order_calculates_total_value(self, client):
        """Test that total_value is calculated correctly from items."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99},
                {"sku": "PSU-501", "name": "Power Supply Unit", "quantity": 50, "unit_price": 125.00}
            ],
            "budget": 10000,
            "lead_time_days": 10
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        # total_value = (100 × 24.99) + (50 × 125.00) = 2499.00 + 6250.00 = 8749.00
        expected_total = (100 * 24.99) + (50 * 125.00)
        assert abs(data["total_value"] - expected_total) < 0.01

    def test_create_restocking_order_generates_order_number(self, client):
        """Test that order number is generated in correct format and increments."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 50, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 10
        }

        response1 = client.post("/api/restocking-orders", json=order_data)
        assert response1.status_code == 201
        order1 = response1.json()

        # Verify format: REST-2025-XXXX
        assert "REST-2025-" in order1["order_number"]
        order_num_1 = order1["order_number"]

        # Create second order
        response2 = client.post("/api/restocking-orders", json=order_data)
        assert response2.status_code == 201
        order2 = response2.json()

        order_num_2 = order2["order_number"]
        # Extract numeric parts and verify second is greater
        num1 = int(order_num_1.split("-")[-1])
        num2 = int(order_num_2.split("-")[-1])
        assert num2 > num1

    def test_create_restocking_order_includes_lead_time(self, client):
        """Test that lead_time_days field is included in response."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 20
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert "lead_time_days" in data
        assert data["lead_time_days"] == 20

    def test_create_restocking_order_calculates_delivery_date(self, client):
        """Test that expected_delivery is calculated as today + lead_time_days."""
        lead_time = 15
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": lead_time
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert "expected_delivery" in data

        # Parse expected delivery and verify it's approximately lead_time days in future
        today = datetime.now().date()
        expected_date = datetime.fromisoformat(data["expected_delivery"]).date()
        delta = (expected_date - today).days

        # Allow 1 day tolerance for test execution time
        assert abs(delta - lead_time) <= 1

    def test_restocking_order_appears_in_orders_list(self, client):
        """Test that created restocking order appears in /api/orders list."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 10
        }

        # Create restocking order
        create_response = client.post("/api/restocking-orders", json=order_data)
        assert create_response.status_code == 201
        created_order = create_response.json()

        # Fetch all orders
        orders_response = client.get("/api/orders")
        assert orders_response.status_code == 200
        all_orders = orders_response.json()

        # Verify created order is in the list
        found = False
        for order in all_orders:
            if order["order_number"] == created_order["order_number"]:
                found = True
                assert order["customer"] == "Internal Restocking"
                assert order["status"] == "Restocking"
                break

        assert found, "Created restocking order not found in /api/orders"

    def test_restocking_orders_filtered_by_customer(self, client):
        """Test that restocking orders can be identified by customer field."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 10
        }

        # Create a restocking order
        create_response = client.post("/api/restocking-orders", json=order_data)
        assert create_response.status_code == 201

        # Fetch all orders
        orders_response = client.get("/api/orders")
        all_orders = orders_response.json()

        # Filter for restocking orders
        restocking_orders = [o for o in all_orders if o["customer"] == "Internal Restocking"]

        # Verify at least one restocking order exists
        assert len(restocking_orders) > 0

        # Verify all restocking orders have correct status
        for order in restocking_orders:
            assert order["status"] == "Restocking"

    def test_restocking_order_with_empty_items(self, client):
        """Test that endpoint handles empty items array correctly."""
        order_data = {
            "items": [],
            "budget": 5000,
            "lead_time_days": 10
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert len(data["items"]) == 0
        assert data["total_value"] == 0  # No items = no cost

    def test_multiple_restocking_orders_increment_number(self, client):
        """Test that order numbers increment correctly when creating multiple orders."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 10
        }

        # Create multiple orders
        order_numbers = []
        for i in range(3):
            response = client.post("/api/restocking-orders", json=order_data)
            assert response.status_code == 201
            data = response.json()
            order_numbers.append(data["order_number"])

        # Extract numeric parts
        nums = [int(on.split("-")[-1]) for on in order_numbers]

        # Verify they are in ascending order
        for i in range(len(nums) - 1):
            assert nums[i] < nums[i + 1], f"Order numbers not incrementing: {order_numbers}"

    def test_create_restocking_order_has_required_fields(self, client):
        """Test that created order has all required fields."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 15
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()

        # Verify all required fields are present
        required_fields = [
            "id", "order_number", "customer", "items", "status",
            "warehouse", "category", "order_date", "expected_delivery",
            "total_value", "lead_time_days"
        ]

        for field in required_fields:
            assert field in data, f"Required field '{field}' missing from response"

    def test_create_restocking_order_has_proper_types(self, client):
        """Test that response fields have correct data types."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 15
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()

        # Verify types
        assert isinstance(data["id"], str)
        assert isinstance(data["order_number"], str)
        assert isinstance(data["customer"], str)
        assert isinstance(data["items"], list)
        assert isinstance(data["status"], str)
        assert isinstance(data["total_value"], (int, float))
        assert isinstance(data["lead_time_days"], int)
        assert isinstance(data["warehouse"], str)
        assert isinstance(data["category"], str)

    def test_create_restocking_order_order_date_is_today(self, client):
        """Test that order_date is set to today's date."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 5000,
            "lead_time_days": 10
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        order_date = datetime.fromisoformat(data["order_date"].replace('Z', '+00:00'))
        today = datetime.now()

        # Order date should be within the last minute (test execution time)
        delta = (today - order_date).total_seconds()
        assert delta >= 0
        assert delta < 60  # Within 60 seconds

    def test_create_restocking_order_with_multiple_items_preserves_all(self, client):
        """Test that all items are preserved when creating order with multiple items."""
        items = [
            {"sku": "PSU-501", "name": "Power Supply Unit", "quantity": 50, "unit_price": 125.00},
            {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99},
            {"sku": "SNS-301", "name": "Sensor Type C", "quantity": 75, "unit_price": 89.99}
        ]
        order_data = {
            "items": items,
            "budget": 20000,
            "lead_time_days": 12
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201

        data = response.json()
        assert len(data["items"]) == 3

        # Verify each item
        for i, item in enumerate(items):
            assert data["items"][i]["sku"] == item["sku"]
            assert data["items"][i]["quantity"] == item["quantity"]
            assert data["items"][i]["unit_price"] == item["unit_price"]

    def test_create_restocking_order_budget_parameter_accepted(self, client):
        """Test that budget parameter is accepted (even if not used server-side)."""
        order_data = {
            "items": [
                {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
            ],
            "budget": 7500,
            "lead_time_days": 10
        }

        response = client.post("/api/restocking-orders", json=order_data)
        assert response.status_code == 201
        # Budget is accepted without error

    def test_create_restocking_order_with_various_lead_times(self, client):
        """Test creating orders with different lead times (5, 15, 30 days)."""
        lead_times = [5, 15, 30]

        for lead_time in lead_times:
            order_data = {
                "items": [
                    {"sku": "WDG-001", "name": "Widget A", "quantity": 100, "unit_price": 24.99}
                ],
                "budget": 5000,
                "lead_time_days": lead_time
            }

            response = client.post("/api/restocking-orders", json=order_data)
            assert response.status_code == 201

            data = response.json()
            assert data["lead_time_days"] == lead_time

            # Verify delivery date is correct
            today = datetime.now().date()
            expected_date = datetime.fromisoformat(data["expected_delivery"]).date()
            delta = (expected_date - today).days
            assert abs(delta - lead_time) <= 1
