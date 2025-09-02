#!/usr/bin/env python3
"""
Script de configuration Stripe pour KaizerForm
Créer les produits et prix pour les abonnements
"""
import stripe
import os
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY', 'sk_test_placeholder')

def create_subscription_products():
    """Créer les produits et prix Stripe pour les abonnements"""
    print("🏗️ Creating Stripe products and prices for KaizerForm...")
    
    # Plans configuration
    plans = [
        {
            "name": "KaizerForm Standard",
            "description": "10 cours, 20 groupes, 20Go de stockage, support prioritaire",
            "price": 9.00,  # €9/mois
            "plan_id": "standard"
        },
        {
            "name": "KaizerForm Pro", 
            "description": "Cours illimités, groupes illimités, 200Go de stockage, analytics avancés",
            "price": 29.00,  # €29/mois
            "plan_id": "pro"
        },
        {
            "name": "KaizerForm Éducation Pro",
            "description": "Tout Pro + réduction -33% + templates éducation + certification Qualiopi",
            "price": 19.00,  # €19/mois (prix réduit)
            "plan_id": "education_pro"
        }
    ]
    
    created_products = {}
    
    for plan in plans:
        try:
            print(f"\n📦 Creating product: {plan['name']}")
            
            # Create product
            product = stripe.Product.create(
                name=plan['name'],
                description=plan['description'],
                type='service',
                metadata={
                    'plan_id': plan['plan_id'],
                    'platform': 'kaizerform'
                }
            )
            
            print(f"✅ Product created: {product.id}")
            
            # Create monthly price
            monthly_price = stripe.Price.create(
                unit_amount=int(plan['price'] * 100),  # Convert to cents
                currency='eur',
                recurring={'interval': 'month'},
                product=product.id,
                nickname=f"{plan['plan_id']}_monthly",
                metadata={
                    'plan_id': plan['plan_id'],
                    'interval': 'monthly'
                }
            )
            
            print(f"✅ Monthly price created: {monthly_price.id} (€{plan['price']}/mois)")
            
            # Create annual price (with 2 months free)
            annual_amount = plan['price'] * 10  # 10 months instead of 12
            annual_price = stripe.Price.create(
                unit_amount=int(annual_amount * 100),  # Convert to cents
                currency='eur', 
                recurring={'interval': 'year'},
                product=product.id,
                nickname=f"{plan['plan_id']}_yearly",
                metadata={
                    'plan_id': plan['plan_id'],
                    'interval': 'yearly'
                }
            )
            
            print(f"✅ Annual price created: {annual_price.id} (€{annual_amount}/an)")
            
            created_products[plan['plan_id']] = {
                'product_id': product.id,
                'monthly_price_id': monthly_price.id,
                'yearly_price_id': annual_price.id,
                'monthly_amount': plan['price'],
                'yearly_amount': annual_amount
            }
            
        except stripe.error.StripeError as e:
            print(f"❌ Error creating {plan['name']}: {e}")
            continue
    
    return created_products

def create_webhook_endpoint():
    """Créer l'endpoint webhook Stripe"""
    print("\n🔗 Creating webhook endpoint...")
    
    webhook_url = "https://kaizerform.com/api/stripe/webhook"  # Production URL
    
    try:
        webhook_endpoint = stripe.WebhookEndpoint.create(
            url=webhook_url,
            enabled_events=[
                'checkout.session.completed',
                'invoice.paid',
                'customer.subscription.updated', 
                'customer.subscription.deleted',
                'payment_intent.succeeded',
                'invoice.payment_failed'
            ],
            description='KaizerForm webhook endpoint'
        )
        
        print(f"✅ Webhook endpoint created: {webhook_endpoint.id}")
        print(f"🔑 Webhook secret: {webhook_endpoint.secret}")
        print(f"📍 URL: {webhook_url}")
        
        return webhook_endpoint
        
    except stripe.error.StripeError as e:
        print(f"❌ Error creating webhook endpoint: {e}")
        return None

def print_environment_variables(products, webhook=None):
    """Print environment variables for production"""
    print("\n" + "="*60)
    print("🔧 ENVIRONMENT VARIABLES FOR PRODUCTION")
    print("="*60)
    
    print("\n# Add these to your production .env file:")
    print("# Stripe Configuration")
    print("STRIPE_SECRET_KEY=sk_live_YOUR_SECRET_KEY")
    print("STRIPE_PUBLISHABLE_KEY=pk_live_YOUR_PUBLISHABLE_KEY")
    
    if webhook:
        print(f"STRIPE_WEBHOOK_SECRET={webhook.secret}")
    
    print("\n# Price ID Mapping (for subscription checkout)")
    for plan_id, data in products.items():
        print(f"STRIPE_PRICE_{plan_id.upper()}_MONTHLY={data['monthly_price_id']}")
        print(f"STRIPE_PRICE_{plan_id.upper()}_YEARLY={data['yearly_price_id']}")

def update_server_price_mapping(products):
    """Generate code to update server.py with actual price IDs"""
    print("\n" + "="*60)
    print("📝 UPDATE server.py WITH THESE PRICE IDs")
    print("="*60)
    
    print("\n# Replace the price_mapping dictionary in create_subscription_checkout:")
    print("price_mapping = {")
    for plan_id, data in products.items():
        stripe_plan = plan_id.upper().replace('_', '_')
        print(f"    SubscriptionPlan.{stripe_plan}: \"{data['monthly_price_id']}\",")
    print("}")
    
    print("\n# For determine_plan_from_price_id function:")
    print("price_plan_mapping = {")
    for plan_id, data in products.items():
        stripe_plan = plan_id.upper().replace('_', '_')
        print(f"    \"{data['monthly_price_id']}\": SubscriptionPlan.{stripe_plan},")
        print(f"    \"{data['yearly_price_id']}\": SubscriptionPlan.{stripe_plan},")
    print("}")

def list_existing_products():
    """List existing Stripe products"""
    print("📋 Existing Stripe products:")
    
    try:
        products = stripe.Product.list(limit=20)
        
        if not products.data:
            print("No products found.")
            return
        
        for product in products.data:
            print(f"\n📦 {product.name} ({product.id})")
            print(f"   Description: {product.description}")
            print(f"   Active: {product.active}")
            
            # Get prices for this product
            prices = stripe.Price.list(product=product.id)
            for price in prices.data:
                amount = price.unit_amount / 100 if price.unit_amount else 0
                interval = price.recurring.interval if price.recurring else 'one-time'
                print(f"   💰 {price.id}: €{amount}/{interval}")
                
    except stripe.error.StripeError as e:
        print(f"❌ Error listing products: {e}")

def main():
    """Main setup function"""
    print("🚀 KaizerForm Stripe Setup")
    print("=" * 50)
    
    # Check if we have a valid API key
    if stripe.api_key == 'sk_test_placeholder':
        print("⚠️  Using placeholder API key. Set STRIPE_SECRET_KEY in .env for actual setup.")
        print("This script will show you what would be created.")
        
        # Show what would be created
        products = {
            'standard': {
                'product_id': 'prod_EXAMPLE_standard',
                'monthly_price_id': 'price_EXAMPLE_standard_monthly',
                'yearly_price_id': 'price_EXAMPLE_standard_yearly',
                'monthly_amount': 9.00,
                'yearly_amount': 90.00
            },
            'pro': {
                'product_id': 'prod_EXAMPLE_pro',
                'monthly_price_id': 'price_EXAMPLE_pro_monthly', 
                'yearly_price_id': 'price_EXAMPLE_pro_yearly',
                'monthly_amount': 29.00,
                'yearly_amount': 290.00
            },
            'education_pro': {
                'product_id': 'prod_EXAMPLE_education_pro',
                'monthly_price_id': 'price_EXAMPLE_education_pro_monthly',
                'yearly_price_id': 'price_EXAMPLE_education_pro_yearly',
                'monthly_amount': 19.00,
                'yearly_amount': 190.00
            }
        }
        
        print_environment_variables(products)
        update_server_price_mapping(products)
        return
    
    # List existing products first
    list_existing_products()
    
    # Ask for confirmation
    confirm = input("\n❓ Do you want to create new products? (y/N): ")
    if confirm.lower() != 'y':
        print("Cancelled.")
        return
    
    # Create products and prices
    products = create_subscription_products()
    
    if not products:
        print("❌ No products were created.")
        return
    
    # Create webhook endpoint
    webhook = create_webhook_endpoint()
    
    # Print configuration
    print_environment_variables(products, webhook)
    update_server_price_mapping(products)
    
    print("\n🎉 Stripe setup complete!")
    print("💡 Don't forget to:")
    print("   1. Update your .env file with the new values")
    print("   2. Update server.py with the price mapping")
    print("   3. Restart your application")
    print("   4. Test the webhook endpoint")

if __name__ == "__main__":
    main()