#!/usr/bin/env python3
"""
Script de test pour les webhooks Stripe de KaizerForm
"""
import requests
import json
import hmac
import hashlib
import time
from datetime import datetime

# Configuration
WEBHOOK_URL = "https://course-hub-30.preview.emergentagent.com/api/stripe/webhook"
WEBHOOK_SECRET = "whsec_placeholder"  # Same as in .env

def create_webhook_signature(payload, secret):
    """Create Stripe webhook signature"""
    timestamp = str(int(time.time()))
    signed_payload = f"{timestamp}.{payload}"
    signature = hmac.new(
        secret.encode('utf-8'),
        signed_payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    return f"t={timestamp},v1={signature}"

def test_checkout_session_completed():
    """Test checkout.session.completed webhook"""
    print("🧪 Testing checkout.session.completed webhook...")
    
    payload = {
        "id": "evt_test_123",
        "object": "event",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_123",
                "mode": "payment",
                "payment_intent": "pi_test_123",
                "customer": "cus_test_123",
                "metadata": {
                    "course_id": "test_course_123",
                    "user_id": "test_user_123",
                    "instructor_id": "test_instructor_123"
                }
            }
        }
    }
    
    return send_webhook(payload)

def test_invoice_paid():
    """Test invoice.paid webhook"""
    print("🧪 Testing invoice.paid webhook...")
    
    payload = {
        "id": "evt_test_456",
        "object": "event", 
        "type": "invoice.paid",
        "data": {
            "object": {
                "id": "in_test_456",
                "customer": "cus_test_123",
                "subscription": "sub_test_123",
                "amount_paid": 2900,  # 29€ in cents
                "status": "paid"
            }
        }
    }
    
    return send_webhook(payload)

def test_subscription_updated():
    """Test customer.subscription.updated webhook"""
    print("🧪 Testing customer.subscription.updated webhook...")
    
    payload = {
        "id": "evt_test_789",
        "object": "event",
        "type": "customer.subscription.updated", 
        "data": {
            "object": {
                "id": "sub_test_123",
                "customer": "cus_test_123",
                "status": "active",
                "current_period_start": int(datetime.now().timestamp()),
                "current_period_end": int(datetime.now().timestamp()) + 30*24*3600,  # +30 days
                "items": {
                    "data": [{
                        "price": {
                            "id": "price_pro_monthly"
                        }
                    }]
                }
            }
        }
    }
    
    return send_webhook(payload)

def test_subscription_deleted():
    """Test customer.subscription.deleted webhook"""
    print("🧪 Testing customer.subscription.deleted webhook...")
    
    payload = {
        "id": "evt_test_999",
        "object": "event",
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": "sub_test_123",
                "customer": "cus_test_123",
                "status": "canceled",
                "current_period_end": int(datetime.now().timestamp()) + 7*24*3600  # +7 days
            }
        }
    }
    
    return send_webhook(payload)

def test_payment_intent_succeeded():
    """Test payment_intent.succeeded webhook"""
    print("🧪 Testing payment_intent.succeeded webhook...")
    
    payload = {
        "id": "evt_test_555",
        "object": "event",
        "type": "payment_intent.succeeded",
        "data": {
            "object": {
                "id": "pi_test_123",
                "amount": 9900,  # 99€ in cents
                "currency": "eur",
                "metadata": {
                    "course_id": "test_course_123",
                    "user_id": "test_user_123"
                }
            }
        }
    }
    
    return send_webhook(payload)

def send_webhook(payload):
    """Send webhook to endpoint"""
    payload_str = json.dumps(payload)
    signature = create_webhook_signature(payload_str, WEBHOOK_SECRET)
    
    headers = {
        'Content-Type': 'application/json',
        'Stripe-Signature': signature
    }
    
    try:
        response = requests.post(WEBHOOK_URL, data=payload_str, headers=headers, timeout=10)
        
        if response.status_code == 200:
            print(f"✅ {payload['type']} - Success: {response.json()}")
            return True
        else:
            print(f"❌ {payload['type']} - Failed: {response.status_code} - {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"❌ {payload['type']} - Error: {e}")
        return False

def test_invalid_signature():
    """Test webhook with invalid signature"""
    print("🧪 Testing invalid signature...")
    
    payload = {
        "id": "evt_test_invalid",
        "object": "event",
        "type": "checkout.session.completed",
        "data": {"object": {}}
    }
    
    payload_str = json.dumps(payload)
    
    headers = {
        'Content-Type': 'application/json',
        'Stripe-Signature': 'invalid_signature'
    }
    
    try:
        response = requests.post(WEBHOOK_URL, data=payload_str, headers=headers, timeout=10)
        
        if response.status_code == 400:
            print(f"✅ Invalid signature correctly rejected: {response.status_code}")
            return True
        else:
            print(f"❌ Invalid signature should be rejected: {response.status_code}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Error testing invalid signature: {e}")
        return False

def main():
    """Run all webhook tests"""
    print("🚀 Starting KaizerForm Webhook Tests")
    print("=" * 50)
    
    tests = [
        test_checkout_session_completed,
        test_invoice_paid,
        test_subscription_updated,
        test_subscription_deleted,
        test_payment_intent_succeeded,
        test_invalid_signature
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        print()
        if test():
            passed += 1
        time.sleep(0.5)  # Small delay between tests
    
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All webhook tests passed!")
        return 0
    else:
        print(f"⚠️ {total - passed} test(s) failed")
        return 1

if __name__ == "__main__":
    exit(main())