from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from catalog.models import Category, Product
from sellers.models import SellerProfile
from .models import Conversation, Message


class ConversationAccessTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.buyer = User.objects.create_user(
            username="message-buyer", email="message-buyer@example.test", password="Strong-test-password-123"
        )
        self.seller_user = User.objects.create_user(
            username="message-seller", email="message-seller@example.test", password="Strong-test-password-123"
        )
        self.other_user = User.objects.create_user(
            username="message-outsider", email="message-outsider@example.test", password="Strong-test-password-123"
        )
        self.seller = SellerProfile.objects.create(
            user=self.seller_user,
            store_name="Messaging Test Store",
            store_slug="messaging-test-store",
        )
        self.category = Category.objects.create(
            name="Messaging Test Category",
            slug="messaging-test-category",
        )
        self.product = Product.objects.create(
            name="Messaging Test Product",
            slug="messaging-test-product",
            category=self.category,
            seller=self.seller,
            sku="MSG-TEST-001",
            price="1000.00",
            status=Product.Status.ACTIVE,
        )
        self.conversation = Conversation.objects.create(
            buyer=self.buyer,
            seller=self.seller,
            product=self.product,
        )
        self.message = Message.objects.create(
            conversation=self.conversation,
            sender=self.buyer,
            body="Is this product available?",
        )

    def test_buyer_and_seller_can_list_their_conversations_and_messages(self):
        for user in (self.buyer, self.seller_user):
            self.client.force_authenticate(user=user)
            conversations = self.client.get(reverse("conversation-list"))
            messages = self.client.get(reverse("message-list"))
            self.assertEqual(conversations.status_code, 200)
            self.assertEqual(messages.status_code, 200)
            self.assertEqual(len(conversations.data.get("results", conversations.data)), 1)
            self.assertEqual(len(messages.data.get("results", messages.data)), 1)

    def test_unrelated_user_cannot_read_or_message_a_conversation(self):
        self.client.force_authenticate(user=self.other_user)
        detail = self.client.get(
            reverse("conversation-detail", args=[self.conversation.pk])
        )
        create_message = self.client.post(
            reverse("message-list"),
            {"conversation": self.conversation.pk, "body": "Private message"},
            format="json",
        )
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(create_message.status_code, 400)
        self.assertEqual(
            Message.objects.filter(conversation=self.conversation).count(), 1
        )

    def test_message_sender_and_read_state_are_server_controlled(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post(
            reverse("message-list"),
            {
                "conversation": self.conversation.pk,
                "sender": self.other_user.pk,
                "body": "A safe reply",
                "read_at": "2026-12-25T12:00:00Z",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        created = Message.objects.get(pk=response.data["id"])
        self.assertEqual(created.sender_id, self.buyer.pk)
        self.assertIsNone(created.read_at)

    def test_seller_can_mark_buyer_messages_read_but_not_change_sender(self):
        self.client.force_authenticate(user=self.seller_user)
        response = self.client.post(
            reverse("conversation-mark-read", args=[self.conversation.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["updated_count"], 1)
        self.message.refresh_from_db()
        self.assertIsNotNone(self.message.read_at)

    def test_outsider_cannot_mark_private_conversation_read(self):
        self.client.force_authenticate(user=self.other_user)
        response = self.client.post(
            reverse("conversation-mark-read", args=[self.conversation.pk])
        )
        self.assertEqual(response.status_code, 404)
        self.message.refresh_from_db()
        self.assertIsNone(self.message.read_at)

    def test_buyer_can_start_a_new_product_conversation(self):
        product = Product.objects.create(
            name="Second Messaging Product",
            slug="second-messaging-product",
            category=self.category,
            seller=self.seller,
            sku="MSG-TEST-002",
            price="2500.00",
            status=Product.Status.ACTIVE,
        )
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post(
            reverse("conversation-start"), {"product": product.pk}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        created = Conversation.objects.get(pk=response.data["id"])
        self.assertEqual(created.buyer_id, self.buyer.pk)
        self.assertEqual(created.seller_id, self.seller.pk)
        self.assertEqual(created.product_id, product.pk)

    def test_start_reuses_existing_buyer_product_conversation(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post(
            reverse("conversation-start"), {"product": self.product.pk}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.conversation.pk)
        self.assertEqual(
            Conversation.objects.filter(
                buyer=self.buyer, seller=self.seller, product=self.product
            ).count(),
            1,
        )

    def test_start_rejects_inactive_product_and_seller_self_contact(self):
        self.client.force_authenticate(user=self.other_user)
        inactive = Product.objects.create(
            name="Inactive Messaging Product",
            slug="inactive-messaging-product",
            category=self.category,
            seller=self.seller,
            sku="MSG-TEST-003",
            price="1000.00",
            status=Product.Status.DRAFT,
        )
        inactive_response = self.client.post(
            reverse("conversation-start"), {"product": inactive.pk}, format="json"
        )
        self.assertEqual(inactive_response.status_code, 404)

        self.client.force_authenticate(user=self.seller_user)
        own_product_response = self.client.post(
            reverse("conversation-start"), {"product": self.product.pk}, format="json"
        )
        self.assertEqual(own_product_response.status_code, 400)

    def test_unrelated_user_cannot_enumerate_private_conversations_or_messages(self):
        self.client.force_authenticate(user=self.other_user)

        conversation_list = self.client.get(reverse("conversation-list"))
        message_list = self.client.get(reverse("message-list"))
        filtered_messages = self.client.get(
            reverse("message-list"), {"conversation": self.conversation.pk}
        )
        message_detail = self.client.get(
            reverse("message-detail", args=[self.message.pk])
        )

        self.assertEqual(conversation_list.status_code, 200)
        self.assertEqual(message_list.status_code, 200)
        self.assertEqual(filtered_messages.status_code, 200)
        self.assertEqual(message_detail.status_code, 404)
        self.assertEqual(
            len(conversation_list.data.get("results", conversation_list.data)), 0
        )
        self.assertEqual(
            len(message_list.data.get("results", message_list.data)), 0
        )
        self.assertEqual(
            len(filtered_messages.data.get("results", filtered_messages.data)), 0
        )

    def test_seller_cannot_access_another_sellers_conversation(self):
        User = get_user_model()
        other_seller_user = User.objects.create_user(
            username="second-message-seller",
            email="second-message-seller@example.test",
            password="Strong-test-password-123",
        )
        other_seller = SellerProfile.objects.create(
            user=other_seller_user,
            store_name="Second Messaging Store",
            store_slug="second-messaging-store",
        )
        other_conversation = Conversation.objects.create(
            buyer=self.buyer, seller=other_seller, product=None
        )

        self.client.force_authenticate(user=self.seller_user)
        response = self.client.get(
            reverse("conversation-detail", args=[other_conversation.pk])
        )
        self.assertEqual(response.status_code, 404)
