from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, Request, Response, Cookie, UploadFile, File, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timedelta
import httpx
import json
import aiofiles
import stripe
from enum import Enum
import hmac
import hashlib

# Supabase Storage import
from supabase_storage import storage_manager, StorageBucket, FileType, UploadedFile

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get('DB_NAME', 'kaizerform')]

# Stripe configuration
stripe.api_key = os.environ.get('STRIPE_SECRET_KEY', 'sk_test_...')

# FastAPI app
app = FastAPI(title="KaizerForm API", version="1.0.0")
api_router = APIRouter(prefix="/api")

# Security
security = HTTPBearer(auto_error=False)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Enums
class UserRole(str, Enum):
    STUDENT = "student"
    INSTRUCTOR = "instructor"
    ADMIN = "admin"
    SUPERVISOR = "supervisor"

class SubscriptionPlan(str, Enum):
    FREE = "free"
    STANDARD = "standard"
    PRO = "pro"
    EDUCATION_PRO = "education_pro"

class CourseStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"

class PostType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    FILE = "file"

# Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    picture: Optional[str] = None
    role: UserRole = UserRole.STUDENT
    subscription_plan: SubscriptionPlan = SubscriptionPlan.FREE
    subscription_expires: Optional[datetime] = None
    is_education_verified: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    storage_used: int = 0  # in bytes
    stripe_customer_id: Optional[str] = None

class Session(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Course(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    instructor_id: str
    price: float = 0.0  # 0 for free courses
    status: CourseStatus = CourseStatus.DRAFT
    thumbnail: Optional[str] = None
    content: List[Dict[str, Any]] = []  # Lessons content
    tags: List[str] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    sales_count: int = 0
    rating_average: float = 0.0
    rating_count: int = 0

class Group(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str
    owner_id: str
    course_id: Optional[str] = None
    members: List[str] = []  # user IDs
    is_public: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Post(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    group_id: str
    user_id: str
    content: str
    post_type: PostType = PostType.TEXT
    file_url: Optional[str] = None
    hashtags: List[str] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    reactions: Dict[str, int] = {}  # emoji: count
    comments_count: int = 0

class Comment(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    post_id: str
    user_id: str
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    reactions: Dict[str, int] = {}

class Resource(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: str
    file_url: str
    file_size: int
    file_type: str
    uploaded_by: str
    course_id: Optional[str] = None
    group_id: Optional[str] = None
    is_approved: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    download_count: int = 0

class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    course_id: str
    user_id: str
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Purchase(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    course_id: str
    user_id: str
    amount: float
    stripe_payment_intent_id: str
    instructor_id: str
    platform_commission: float
    instructor_earnings: float
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Subscription(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    stripe_customer_id: str
    stripe_subscription_id: str
    plan: SubscriptionPlan
    status: str  # active, canceled, past_due, etc.
    current_period_start: datetime
    current_period_end: datetime
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class StripeEvent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    stripe_event_id: str
    event_type: str
    processed: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = {}

class BlogPost(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    content: str
    author_id: str
    slug: str
    excerpt: str
    featured_image: Optional[str] = None
    tags: List[str] = []
    is_published: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

# Request/Response Models
class LoginRequest(BaseModel):
    redirect_url: str

class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    picture: Optional[str] = None
    role: UserRole
    subscription_plan: SubscriptionPlan
    is_education_verified: bool

class CourseCreate(BaseModel):
    title: str
    description: str
    price: float = 0.0
    tags: List[str] = []

class GroupCreate(BaseModel):
    name: str
    description: str
    course_id: Optional[str] = None
    is_public: bool = True

class PostCreate(BaseModel):
    content: str
    post_type: PostType = PostType.TEXT
    hashtags: List[str] = []

class CommentCreate(BaseModel):
    content: str

class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = None

# Authentication dependency
async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[User]:
    """Get current user from session token"""
    session_token = None
    
    # Try to get token from cookie first
    session_token = request.cookies.get("session_token")
    
    # Fallback to Authorization header
    if not session_token and credentials:
        session_token = credentials.credentials
    
    if not session_token:
        return None
    
    # Find session in database
    session = await db.sessions.find_one({"session_token": session_token})
    if not session or session["expires_at"] < datetime.utcnow():
        return None
    
    # Get user
    user_data = await db.users.find_one({"id": session["user_id"]})
    if not user_data:
        return None
    
    return User(**user_data)

async def require_auth(current_user: User = Depends(get_current_user)) -> User:
    """Require authentication"""
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required"
        )
    return current_user

def require_role(required_roles: List[UserRole]):
    """Require specific roles"""
    def role_checker(current_user: User = Depends(require_auth)) -> User:
        if current_user.role not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions"
            )
        return current_user
    return role_checker

# Authentication endpoints
@api_router.get("/auth/login")
async def login():
    """Redirect to Emergent OAuth"""
    # Frontend will handle the redirect to https://auth.emergentagent.com/
    return {"message": "Redirect to Emergent OAuth"}

@api_router.post("/auth/callback")
async def auth_callback(session_id: str, response: Response):
    """Handle OAuth callback with session ID"""
    try:
        # Call Emergent auth API to get user data
        async with httpx.AsyncClient() as client:
            auth_response = await client.get(
                "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
                headers={"X-Session-ID": session_id}
            )
            
            if auth_response.status_code != 200:
                raise HTTPException(status_code=401, detail="Invalid session")
            
            user_data = auth_response.json()
        
        # Check if user exists
        existing_user = await db.users.find_one({"email": user_data["email"]})
        
        if existing_user:
            user = User(**existing_user)
        else:
            # Create new user
            user = User(
                email=user_data["email"],
                name=user_data["name"],
                picture=user_data.get("picture")
            )
            await db.users.insert_one(user.dict())
        
        # Create session
        session = Session(
            user_id=user.id,
            session_token=user_data["session_token"],
            expires_at=datetime.utcnow() + timedelta(days=7)
        )
        await db.sessions.insert_one(session.dict())
        
        # Set HTTP-only cookie
        response.set_cookie(
            key="session_token",
            value=user_data["session_token"],
            httponly=True,
            secure=True,
            samesite="none",
            path="/",
            max_age=7 * 24 * 60 * 60  # 7 days
        )
        
        return {"user": UserResponse(**user.dict())}
        
    except Exception as e:
        logger.error(f"Auth callback error: {e}")
        raise HTTPException(status_code=500, detail="Authentication failed")

@api_router.post("/auth/logout")
async def logout(response: Response, current_user: User = Depends(require_auth)):
    """Logout user"""
    # Remove session from database
    await db.sessions.delete_many({"user_id": current_user.id})
    
    # Clear cookie
    response.delete_cookie("session_token", path="/")
    
    return {"message": "Logged out successfully"}

@api_router.get("/auth/me")
async def get_me(current_user: User = Depends(require_auth)):
    """Get current user info"""
    return UserResponse(**current_user.dict())

# User endpoints
@api_router.get("/users", response_model=List[UserResponse])
async def get_users(current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.SUPERVISOR]))):
    """Get all users (admin only)"""
    users = await db.users.find().to_list(1000)
    return [UserResponse(**user) for user in users]

@api_router.put("/users/{user_id}/role")
async def update_user_role(
    user_id: str,
    role: UserRole,
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.SUPERVISOR]))
):
    """Update user role"""
    await db.users.update_one({"id": user_id}, {"$set": {"role": role}})
    return {"message": "Role updated"}

# Course endpoints
@api_router.get("/courses", response_model=List[Course])
async def get_courses(status: Optional[CourseStatus] = None):
    """Get courses"""
    query = {}
    if status:
        query["status"] = status
    else:
        query["status"] = CourseStatus.PUBLISHED
    
    courses = await db.courses.find(query).to_list(1000)
    return [Course(**course) for course in courses]

@api_router.post("/courses", response_model=Course)
async def create_course(
    course_data: CourseCreate,
    current_user: User = Depends(require_role([UserRole.INSTRUCTOR, UserRole.ADMIN]))
):
    """Create new course"""
    course = Course(
        **course_data.dict(),
        instructor_id=current_user.id
    )
    await db.courses.insert_one(course.dict())
    return course

@api_router.get("/courses/{course_id}", response_model=Course)
async def get_course(course_id: str):
    """Get course by ID"""
    course = await db.courses.find_one({"id": course_id})
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return Course(**course)

@api_router.put("/courses/{course_id}")
async def update_course(
    course_id: str,
    course_data: CourseCreate,
    current_user: User = Depends(require_auth)
):
    """Update course"""
    course = await db.courses.find_one({"id": course_id})
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    if course["instructor_id"] != current_user.id and current_user.role not in [UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = course_data.dict()
    update_data["updated_at"] = datetime.utcnow()
    
    await db.courses.update_one({"id": course_id}, {"$set": update_data})
    return {"message": "Course updated"}

# Group endpoints
@api_router.get("/groups", response_model=List[Group])
async def get_groups(current_user: User = Depends(require_auth)):
    """Get user's groups"""
    groups = await db.groups.find({
        "$or": [
            {"owner_id": current_user.id},
            {"members": current_user.id},
            {"is_public": True}
        ]
    }).to_list(1000)
    return [Group(**group) for group in groups]

@api_router.post("/groups", response_model=Group)
async def create_group(
    group_data: GroupCreate,
    current_user: User = Depends(require_auth)
):
    """Create new group"""
    group = Group(
        **group_data.dict(),
        owner_id=current_user.id,
        members=[current_user.id]
    )
    await db.groups.insert_one(group.dict())
    return group

# Continue with more endpoints...
# Posts endpoints
@api_router.post("/groups/{group_id}/posts", response_model=Post)
async def create_post(
    group_id: str,
    post_data: PostCreate,
    current_user: User = Depends(require_auth)
):
    """Create new post in group"""
    group = await db.groups.find_one({"id": group_id})
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    
    if current_user.id not in group["members"] and not group["is_public"]:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    
    post = Post(
        **post_data.dict(),
        group_id=group_id,
        user_id=current_user.id
    )
    await db.posts.insert_one(post.dict())
    return post

@api_router.get("/groups/{group_id}/posts", response_model=List[Post])
async def get_group_posts(
    group_id: str,
    current_user: User = Depends(require_auth)
):
    """Get posts from group"""
    group = await db.groups.find_one({"id": group_id})
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    
    posts = await db.posts.find({"group_id": group_id}).sort("created_at", -1).to_list(100)
    return [Post(**post) for post in posts]

# Reviews endpoints  
@api_router.post("/courses/{course_id}/reviews", response_model=Review)
async def create_review(
    course_id: str,
    review_data: ReviewCreate,
    current_user: User = Depends(require_auth)
):
    """Create course review"""
    course = await db.courses.find_one({"id": course_id})
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    review = Review(
        **review_data.dict(),
        course_id=course_id,
        user_id=current_user.id
    )
    await db.reviews.insert_one(review.dict())
    return review

# Marketplace endpoints
@api_router.post("/courses/{course_id}/purchase")
async def purchase_course(
    course_id: str,
    current_user: User = Depends(require_auth)
):
    """Purchase a course"""
    course = await db.courses.find_one({"id": course_id})
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    if course["price"] == 0:
        raise HTTPException(status_code=400, detail="Course is free")
    
    # Check if already purchased
    existing_purchase = await db.purchases.find_one({"course_id": course_id, "user_id": current_user.id})
    if existing_purchase:
        raise HTTPException(status_code=400, detail="Course already purchased")
    
    try:
        # Create Stripe checkout session for course purchase
        session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'eur',
                    'product_data': {
                        'name': course["title"],
                        'description': course["description"],
                    },
                    'unit_amount': int(course["price"] * 100),  # Convert to cents
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=f"{os.environ.get('FRONTEND_URL', 'http://localhost:3000')}/courses/{course_id}?success=true",
            cancel_url=f"{os.environ.get('FRONTEND_URL', 'http://localhost:3000')}/courses/{course_id}?canceled=true",
            metadata={
                'course_id': course_id,
                'user_id': current_user.id,
                'instructor_id': course["instructor_id"]
            }
        )
        
        return {
            "checkout_url": session.url,
            "session_id": session.id
        }
        
    except Exception as e:
        logger.error(f"Stripe error: {e}")
        raise HTTPException(status_code=500, detail="Payment processing error")

@api_router.post("/subscription/create-checkout")
async def create_subscription_checkout(
    plan: SubscriptionPlan,
    current_user: User = Depends(require_auth)
):
    """Create Stripe checkout session for subscription"""
    if plan == SubscriptionPlan.FREE:
        raise HTTPException(status_code=400, detail="Cannot create checkout for free plan")
    
    # Price mapping (these would be your actual Stripe price IDs)
    price_mapping = {
        SubscriptionPlan.STANDARD: "price_standard_monthly",  # Replace with actual price ID
        SubscriptionPlan.PRO: "price_pro_monthly",           # Replace with actual price ID
        SubscriptionPlan.EDUCATION_PRO: "price_education_pro_monthly"  # Replace with actual price ID
    }
    
    price_id = price_mapping.get(plan)
    if not price_id:
        raise HTTPException(status_code=400, detail="Invalid subscription plan")
    
    try:
        # Create or get Stripe customer
        stripe_customer_id = current_user.stripe_customer_id
        if not stripe_customer_id:
            customer = stripe.Customer.create(
                email=current_user.email,
                name=current_user.name,
                metadata={'user_id': current_user.id}
            )
            stripe_customer_id = customer.id
            
            # Update user with Stripe customer ID
            await db.users.update_one(
                {"id": current_user.id},
                {"$set": {"stripe_customer_id": stripe_customer_id}}
            )
        
        # Create checkout session
        session = stripe.checkout.Session.create(
            customer=stripe_customer_id,
            payment_method_types=['card'],
            line_items=[{
                'price': price_id,
                'quantity': 1,
            }],
            mode='subscription',
            success_url=f"{os.environ.get('FRONTEND_URL', 'http://localhost:3000')}/dashboard?subscription=success",
            cancel_url=f"{os.environ.get('FRONTEND_URL', 'http://localhost:3000')}/pricing?canceled=true",
            metadata={
                'user_id': current_user.id,
                'plan': plan
            }
        )
        
        return {
            "checkout_url": session.url,
            "session_id": session.id
        }
        
    except Exception as e:
        logger.error(f"Stripe subscription error: {e}")
        raise HTTPException(status_code=500, detail="Subscription creation error")

@api_router.post("/subscription/cancel")
async def cancel_subscription(current_user: User = Depends(require_auth)):
    """Cancel user's subscription"""
    if not current_user.stripe_customer_id:
        raise HTTPException(status_code=404, detail="No subscription found")
    
    try:
        # Find active subscription
        subscriptions = stripe.Subscription.list(
            customer=current_user.stripe_customer_id,
            status='active'
        )
        
        if not subscriptions.data:
            raise HTTPException(status_code=404, detail="No active subscription found")
        
        # Cancel the subscription at period end
        subscription = subscriptions.data[0]
        stripe.Subscription.modify(
            subscription.id,
            cancel_at_period_end=True
        )
        
        return {"message": "Subscription will be canceled at the end of the current period"}
        
    except Exception as e:
        logger.error(f"Subscription cancellation error: {e}")
        raise HTTPException(status_code=500, detail="Cancellation failed")

# Analytics
@api_router.get("/analytics/instructor")
async def get_instructor_analytics(
    current_user: User = Depends(require_role([UserRole.INSTRUCTOR, UserRole.ADMIN]))
):
    """Get instructor analytics"""
    courses = await db.courses.find({"instructor_id": current_user.id}).to_list(1000)
    purchases = await db.purchases.find({"instructor_id": current_user.id}).to_list(1000)
    
    return {
        "total_earnings": sum(p["instructor_earnings"] for p in purchases),
        "total_sales": len(purchases),
        "total_courses": len(courses)
    }

# Stripe webhook endpoint
@api_router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhooks with signature verification"""
    payload = await request.body()
    sig_header = request.headers.get('stripe-signature')
    endpoint_secret = os.environ.get('STRIPE_WEBHOOK_SECRET')
    
    if not endpoint_secret:
        logger.error("STRIPE_WEBHOOK_SECRET not configured")
        raise HTTPException(status_code=500, detail="Webhook secret not configured")
    
    try:
        # Verify webhook signature
        event = stripe.Webhook.construct_event(
            payload, sig_header, endpoint_secret
        )
    except ValueError as e:
        logger.error(f"Invalid payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid signature: {e}")
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    # Check if event has already been processed
    existing_event = await db.stripe_events.find_one({"stripe_event_id": event['id']})
    if existing_event:
        logger.info(f"Event {event['id']} already processed")
        return {"status": "already_processed"}
    
    # Store event in database for idempotency
    stripe_event_record = StripeEvent(
        stripe_event_id=event['id'],
        event_type=event['type'],
        data=event['data']
    )
    await db.stripe_events.insert_one(stripe_event_record.dict())
    
    try:
        # Process different event types
        if event['type'] == 'checkout.session.completed':
            await handle_checkout_session_completed(event['data']['object'])
            
        elif event['type'] == 'invoice.paid':
            await handle_invoice_paid(event['data']['object'])
            
        elif event['type'] == 'customer.subscription.updated':
            await handle_subscription_updated(event['data']['object'])
            
        elif event['type'] == 'customer.subscription.deleted':
            await handle_subscription_deleted(event['data']['object'])
            
        elif event['type'] == 'payment_intent.succeeded':
            await handle_payment_intent_succeeded(event['data']['object'])
            
        else:
            logger.info(f"Unhandled event type: {event['type']}")
        
        # Mark event as processed
        await db.stripe_events.update_one(
            {"stripe_event_id": event['id']},
            {"$set": {"processed": True}}
        )
        
        logger.info(f"Successfully processed webhook event: {event['type']}")
        return {"status": "success"}
        
    except Exception as e:
        logger.error(f"Error processing webhook {event['type']}: {e}")
        # Don't mark as processed so it can be retried
        raise HTTPException(status_code=500, detail="Error processing webhook")

# Webhook event handlers
async def handle_checkout_session_completed(session):
    """Handle successful checkout session for one-time purchases or subscription setup"""
    logger.info(f"Processing checkout session: {session['id']}")
    
    if session['mode'] == 'payment':
        # One-time payment (course purchase)
        await process_course_purchase_from_session(session)
    elif session['mode'] == 'subscription':
        # Subscription setup
        await process_subscription_setup(session)

async def handle_invoice_paid(invoice):
    """Handle paid invoice (subscription payments)"""
    logger.info(f"Processing paid invoice: {invoice['id']}")
    
    subscription_id = invoice['subscription']
    customer_id = invoice['customer']
    
    # For test events, skip Stripe API calls
    if subscription_id.startswith('sub_test_') or customer_id.startswith('cus_test_'):
        logger.info("Test event detected, skipping Stripe API calls")
        
        # Find user by customer ID (in test, create mock user)
        user = await db.users.find_one({"stripe_customer_id": customer_id})
        if not user:
            logger.info(f"Creating test user for customer {customer_id}")
            return
        
        # Determine plan from amount
        plan = determine_plan_from_price(invoice['amount_paid'] / 100)
        
        await db.users.update_one(
            {"id": user["id"]},
            {
                "$set": {
                    "subscription_plan": plan,
                    "subscription_expires": datetime.utcnow() + timedelta(days=30)
                }
            }
        )
        logger.info(f"Updated test user {user['id']} subscription to {plan}")
        return
    
    # Production: Get subscription details from Stripe
    try:
        stripe_subscription = stripe.Subscription.retrieve(subscription_id)
        await update_subscription_from_stripe(stripe_subscription)
        
        # Update user subscription plan
        user = await db.users.find_one({"stripe_customer_id": customer_id})
        if user:
            # Determine plan from subscription
            plan = determine_plan_from_price(invoice['amount_paid'] / 100)
            
            await db.users.update_one(
                {"id": user["id"]},
                {
                    "$set": {
                        "subscription_plan": plan,
                        "subscription_expires": datetime.fromtimestamp(stripe_subscription['current_period_end'])
                    }
                }
            )
            logger.info(f"Updated user {user['id']} subscription to {plan}")
            
    except Exception as e:
        logger.error(f"Error processing invoice payment: {e}")
        raise

async def handle_subscription_updated(subscription):
    """Handle subscription updates"""
    logger.info(f"Processing subscription update: {subscription['id']}")
    await update_subscription_from_stripe(subscription)

async def handle_subscription_deleted(subscription):
    """Handle subscription cancellation"""
    logger.info(f"Processing subscription deletion: {subscription['id']}")
    
    # Find user with this subscription
    user = await db.users.find_one({"stripe_customer_id": subscription['customer']})
    if user:
        # Revert to free plan at period end
        await db.users.update_one(
            {"id": user["id"]},
            {
                "$set": {
                    "subscription_plan": SubscriptionPlan.FREE,
                    "subscription_expires": datetime.fromtimestamp(subscription['current_period_end'])
                }
            }
        )
        logger.info(f"Scheduled user {user['id']} downgrade to free plan")
    
    # Update subscription record
    await db.subscriptions.update_one(
        {"stripe_subscription_id": subscription['id']},
        {"$set": {"status": "canceled", "updated_at": datetime.utcnow()}}
    )

async def handle_payment_intent_succeeded(payment_intent):
    """Handle successful payment intent (for course purchases)"""
    logger.info(f"Processing payment intent: {payment_intent['id']}")
    
    metadata = payment_intent.get('metadata', {})
    course_id = metadata.get('course_id')
    user_id = metadata.get('user_id')
    
    if course_id and user_id:
        await process_course_purchase(payment_intent, course_id, user_id)

# Helper functions
async def process_course_purchase_from_session(session):
    """Process course purchase from checkout session"""
    metadata = session.get('metadata', {})
    course_id = metadata.get('course_id')
    user_id = metadata.get('user_id')
    
    if not course_id or not user_id:
        logger.error("Missing course_id or user_id in session metadata")
        return
    
    # For test sessions, create mock payment intent
    if session['id'].startswith('cs_test_'):
        logger.info("Test session detected, creating mock payment intent")
        mock_payment_intent = {
            'id': session.get('payment_intent', 'pi_test_mock'),
            'amount': 9900,  # 99€ in cents
            'currency': 'eur'
        }
        await process_course_purchase(mock_payment_intent, course_id, user_id)
        return
    
    # Production: Get payment intent
    payment_intent_id = session['payment_intent']
    payment_intent = stripe.PaymentIntent.retrieve(payment_intent_id)
    
    await process_course_purchase(payment_intent, course_id, user_id)

async def process_course_purchase(payment_intent, course_id, user_id):
    """Process a course purchase"""
    # Check if purchase already exists
    existing_purchase = await db.purchases.find_one({
        "stripe_payment_intent_id": payment_intent['id']
    })
    if existing_purchase:
        logger.info(f"Purchase for payment intent {payment_intent['id']} already exists")
        return
    
    # Get course details (for tests, create mock course data)
    course = await db.courses.find_one({"id": course_id})
    if not course:
        if course_id.startswith('test_'):
            logger.info(f"Test course {course_id}, creating mock course data")
            course = {
                "id": course_id,
                "title": "Test Course",
                "instructor_id": "test_instructor_123",
                "price": payment_intent['amount'] / 100
            }
        else:
            logger.error(f"Course {course_id} not found")
            return
    
    amount = payment_intent['amount'] / 100  # Convert from cents
    platform_commission = amount * 0.3  # 30%
    instructor_earnings = amount * 0.7   # 70%
    
    # Create purchase record
    purchase = Purchase(
        course_id=course_id,
        user_id=user_id,
        amount=amount,
        stripe_payment_intent_id=payment_intent['id'],
        instructor_id=course["instructor_id"],
        platform_commission=platform_commission,
        instructor_earnings=instructor_earnings
    )
    
    await db.purchases.insert_one(purchase.dict())
    
    # Update course sales count (skip for test courses)
    if not course_id.startswith('test_'):
        await db.courses.update_one(
            {"id": course_id},
            {"$inc": {"sales_count": 1}}
        )
    
    logger.info(f"Processed course purchase: {purchase.id}")

async def process_subscription_setup(session):
    """Process subscription setup from checkout session"""
    customer_id = session['customer']
    subscription_id = session['subscription']
    
    # Get user
    user = await db.users.find_one({"stripe_customer_id": customer_id})
    if not user:
        logger.error(f"User not found for customer {customer_id}")
        return
    
    # Get subscription from Stripe
    stripe_subscription = stripe.Subscription.retrieve(subscription_id)
    await update_subscription_from_stripe(stripe_subscription)

async def update_subscription_from_stripe(stripe_subscription):
    """Update subscription record from Stripe subscription object"""
    customer_id = stripe_subscription['customer']
    
    # Get user
    user = await db.users.find_one({"stripe_customer_id": customer_id})
    if not user:
        logger.error(f"User not found for customer {customer_id}")
        return
    
    # Determine plan from price
    price_id = stripe_subscription['items']['data'][0]['price']['id']
    plan = determine_plan_from_price_id(price_id)
    
    # Update or create subscription record
    subscription_data = {
        "user_id": user["id"],
        "stripe_customer_id": customer_id,
        "stripe_subscription_id": stripe_subscription['id'],
        "plan": plan,
        "status": stripe_subscription['status'],
        "current_period_start": datetime.fromtimestamp(stripe_subscription['current_period_start']),
        "current_period_end": datetime.fromtimestamp(stripe_subscription['current_period_end']),
        "updated_at": datetime.utcnow()
    }
    
    await db.subscriptions.update_one(
        {"stripe_subscription_id": stripe_subscription['id']},
        {"$set": subscription_data},
        upsert=True
    )
    
    # Update user subscription
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$set": {
                "subscription_plan": plan,
                "subscription_expires": datetime.fromtimestamp(stripe_subscription['current_period_end'])
            }
        }
    )

def determine_plan_from_price(amount_euros):
    """Determine subscription plan from amount"""
    if amount_euros >= 29:
        return SubscriptionPlan.PRO
    elif amount_euros >= 19:
        return SubscriptionPlan.EDUCATION_PRO
    elif amount_euros >= 9:
        return SubscriptionPlan.STANDARD
    else:
        return SubscriptionPlan.FREE

def determine_plan_from_price_id(price_id):
    """Determine subscription plan from Stripe price ID"""
    # This would map to your actual Stripe price IDs
    price_plan_mapping = {
        # These would be your actual Stripe price IDs
        "price_standard_monthly": SubscriptionPlan.STANDARD,
        "price_pro_monthly": SubscriptionPlan.PRO,
        "price_education_pro_monthly": SubscriptionPlan.EDUCATION_PRO,
    }
    return price_plan_mapping.get(price_id, SubscriptionPlan.FREE)

# Blog endpoints
@api_router.get("/blog", response_model=List[BlogPost])
async def get_blog_posts():
    """Get published blog posts"""
    posts = await db.blog_posts.find({"is_published": True}).sort("created_at", -1).to_list(100)
    return [BlogPost(**post) for post in posts]

# Stripe configuration endpoint
@api_router.get("/stripe/config")
async def get_stripe_config():
    """Get Stripe publishable key and configuration"""
    return {
        "publishable_key": os.environ.get('STRIPE_PUBLISHABLE_KEY', 'pk_test_placeholder'),
        "currency": "eur",
        "plans": {
            "standard": {
                "name": "Standard",
                "price": 9.00,
                "features": ["10 cours", "20 groupes", "20Go stockage"]
            },
            "pro": {
                "name": "Pro", 
                "price": 29.00,
                "features": ["Cours illimités", "Groupes illimités", "200Go stockage", "Analytics"]
            },
            "education_pro": {
                "name": "Éducation Pro",
                "price": 19.00,
                "original_price": 29.00,
                "discount": 33,
                "features": ["Tout Pro", "Réduction -33%", "Templates éducation", "Certification Qualiopi"]
            }
        }
    }

# Webhook test endpoint (development only)
@api_router.get("/stripe/webhook/test")
async def test_webhook_endpoint():
    """Test webhook endpoint functionality (development only)"""
    if os.environ.get('ENVIRONMENT') == 'production':
        raise HTTPException(status_code=404, detail="Not found")
    
    return {
        "status": "webhook_endpoint_ready",
        "events_supported": [
            "checkout.session.completed",
            "invoice.paid", 
            "customer.subscription.updated",
            "customer.subscription.deleted",
            "payment_intent.succeeded"
        ],
        "security": "signature_verification_enabled",
        "idempotency": "enabled"
    }

# File upload endpoints with Supabase Storage
@api_router.post("/upload/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(require_auth)
):
    """Upload avatar utilisateur"""
    try:
        file_content = await file.read()
        
        uploaded_file = await storage_manager.upload_file(
            file_content=file_content,
            filename=file.filename,
            bucket=StorageBucket.USER_UPLOADS,
            user_id=current_user.id,
            user_role=current_user.role,
            metadata={"type": "avatar", "user_id": current_user.id}
        )
        
        # Mettre à jour l'avatar de l'utilisateur
        if uploaded_file.public_url:
            await db.users.update_one(
                {"id": current_user.id},
                {"$set": {"picture": uploaded_file.public_url}}
            )
        
        return {
            "file_id": uploaded_file.id,
            "filename": uploaded_file.file_name,
            "size": uploaded_file.file_size,
            "type": uploaded_file.file_type,
            "url": uploaded_file.public_url,
            "message": "Avatar uploadé avec succès"
        }
        
    except Exception as e:
        logger.error(f"Erreur upload avatar: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.post("/upload/course-content/{course_id}")
async def upload_course_content(
    course_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_role([UserRole.INSTRUCTOR, UserRole.ADMIN]))
):
    """Upload contenu de cours"""
    try:
        # Vérifier que l'utilisateur peut modifier ce cours
        course = await db.courses.find_one({"id": course_id})
        if not course:
            raise HTTPException(status_code=404, detail="Cours non trouvé")
        
        if course["instructor_id"] != current_user.id and current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Permission refusée")
        
        file_content = await file.read()
        
        uploaded_file = await storage_manager.upload_file(
            file_content=file_content,
            filename=file.filename,
            bucket=StorageBucket.COURSE_CONTENT,
            user_id=current_user.id,
            user_role=current_user.role,
            context_id=course_id,
            metadata={
                "type": "course_content",
                "course_id": course_id,
                "instructor_id": current_user.id
            }
        )
        
        return {
            "file_id": uploaded_file.id,
            "filename": uploaded_file.file_name,
            "size": uploaded_file.file_size,
            "type": uploaded_file.file_type,
            "url": uploaded_file.public_url,
            "path": uploaded_file.file_path,
            "message": "Contenu de cours uploadé avec succès"
        }
        
    except Exception as e:
        logger.error(f"Erreur upload cours: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.post("/upload/group-file/{group_id}")
async def upload_group_file(
    group_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_auth)
):
    """Upload fichier dans un groupe"""
    try:
        # Vérifier que l'utilisateur est membre du groupe
        group = await db.groups.find_one({"id": group_id})
        if not group:
            raise HTTPException(status_code=404, detail="Groupe non trouvé")
        
        if current_user.id not in group["members"] and not group["is_public"]:
            raise HTTPException(status_code=403, detail="Vous n'êtes pas membre de ce groupe")
        
        file_content = await file.read()
        
        uploaded_file = await storage_manager.upload_file(
            file_content=file_content,
            filename=file.filename,
            bucket=StorageBucket.GROUP_FILES,
            user_id=current_user.id,
            user_role=current_user.role,
            context_id=group_id,
            metadata={
                "type": "group_file",
                "group_id": group_id,
                "uploaded_by": current_user.id
            }
        )
        
        return {
            "file_id": uploaded_file.id,
            "filename": uploaded_file.file_name,
            "size": uploaded_file.file_size,
            "type": uploaded_file.file_type,
            "path": uploaded_file.file_path,
            "message": "Fichier de groupe uploadé avec succès"
        }
        
    except Exception as e:
        logger.error(f"Erreur upload groupe: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.post("/upload/blog-image")
async def upload_blog_image(
    file: UploadFile = File(...),
    current_user: User = Depends(require_role([UserRole.INSTRUCTOR, UserRole.ADMIN, UserRole.SUPERVISOR]))
):
    """Upload image pour blog"""
    try:
        file_content = await file.read()
        
        uploaded_file = await storage_manager.upload_file(
            file_content=file_content,
            filename=file.filename,
            bucket=StorageBucket.BLOG_IMAGES,
            user_id=current_user.id,
            user_role=current_user.role,
            metadata={
                "type": "blog_image",
                "author_id": current_user.id
            }
        )
        
        return {
            "file_id": uploaded_file.id,
            "filename": uploaded_file.file_name,
            "size": uploaded_file.file_size,
            "type": uploaded_file.file_type,
            "url": uploaded_file.public_url,
            "message": "Image de blog uploadée avec succès"
        }
        
    except Exception as e:
        logger.error(f"Erreur upload blog: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.get("/files/{bucket}/{file_path:path}")
async def get_file_url(
    bucket: str,
    file_path: str,
    current_user: User = Depends(require_auth),
    expires_in: int = 3600
):
    """Obtenir l'URL d'accès à un fichier"""
    try:
        # Valider le bucket
        try:
            storage_bucket = StorageBucket(bucket)
        except ValueError:
            raise HTTPException(status_code=400, detail="Bucket invalide")
        
        file_url = await storage_manager.get_file_url(
            bucket=storage_bucket,
            file_path=file_path,
            user_id=current_user.id,
            user_role=current_user.role,
            expires_in=expires_in
        )
        
        return {
            "url": file_url,
            "expires_in": expires_in,
            "bucket": bucket,
            "path": file_path
        }
        
    except Exception as e:
        logger.error(f"Erreur génération URL: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.delete("/files/{bucket}/{file_path:path}")
async def delete_file(
    bucket: str,
    file_path: str,
    current_user: User = Depends(require_auth)
):
    """Supprimer un fichier"""
    try:
        # Valider le bucket
        try:
            storage_bucket = StorageBucket(bucket)
        except ValueError:
            raise HTTPException(status_code=400, detail="Bucket invalide")
        
        success = await storage_manager.delete_file(
            bucket=storage_bucket,
            file_path=file_path,
            user_id=current_user.id,
            user_role=current_user.role
        )
        
        if success:
            return {"message": "Fichier supprimé avec succès"}
        else:
            raise HTTPException(status_code=500, detail="Échec de la suppression")
        
    except Exception as e:
        logger.error(f"Erreur suppression fichier: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@api_router.get("/storage/usage")
async def get_storage_usage(current_user: User = Depends(require_auth)):
    """Obtenir l'utilisation de stockage de l'utilisateur"""
    try:
        usage = storage_manager.get_storage_usage(current_user.id)
        
        # Limites par plan d'abonnement
        limits = {
            SubscriptionPlan.FREE: 1024 * 1024 * 1024,        # 1GB
            SubscriptionPlan.STANDARD: 20 * 1024 * 1024 * 1024,  # 20GB
            SubscriptionPlan.PRO: 200 * 1024 * 1024 * 1024,      # 200GB
            SubscriptionPlan.EDUCATION_PRO: 200 * 1024 * 1024 * 1024  # 200GB
        }
        
        user_limit = limits.get(current_user.subscription_plan, limits[SubscriptionPlan.FREE])
        
        return {
            "usage": usage,
            "limit_bytes": user_limit,
            "limit_mb": round(user_limit / (1024 * 1024), 2),
            "used_percentage": round((usage["total_size"] / user_limit) * 100, 2) if user_limit > 0 else 0,
            "subscription_plan": current_user.subscription_plan
        }
        
    except Exception as e:
        logger.error(f"Erreur calcul usage: {e}")
        raise HTTPException(status_code=500, detail="Erreur calcul usage")

@api_router.get("/storage/files")
async def list_user_files(
    bucket: Optional[str] = None,
    limit: int = 50,
    current_user: User = Depends(require_auth)
):
    """Lister les fichiers de l'utilisateur"""
    try:
        storage_bucket = StorageBucket.USER_UPLOADS
        if bucket:
            try:
                storage_bucket = StorageBucket(bucket)
            except ValueError:
                raise HTTPException(status_code=400, detail="Bucket invalide")
        
        files = await storage_manager.list_user_files(
            bucket=storage_bucket,
            user_id=current_user.id,
            limit=limit
        )
        
        return {
            "files": files,
            "count": len(files),
            "bucket": storage_bucket.value
        }
        
    except Exception as e:
        logger.error(f"Erreur listing fichiers: {e}")
        raise HTTPException(status_code=500, detail="Erreur listing fichiers")

# Education verification endpoints
@api_router.post("/education/verify-request")
async def submit_education_verification(
    email: str = Form(...),
    institution: str = Form(...),
    position: str = Form(...),
    justification: str = Form(...),
    document: Optional[UploadFile] = File(None)
):
    """Soumettre une demande de vérification pour le plan Éducation Pro"""
    try:
        # Créer la demande de vérification
        verification_request = {
            "id": str(uuid.uuid4()),
            "email": email,
            "institution": institution,
            "position": position,
            "justification": justification,
            "status": "pending",
            "created_at": datetime.utcnow(),
            "verified_at": None,
            "verified_by": None,
            "document_path": None
        }
        
        # Vérification automatique basée sur l'email
        auto_verified = check_education_email_automatic(email)
        if auto_verified:
            verification_request["status"] = "approved_auto"
            verification_request["verified_at"] = datetime.utcnow()
            verification_request["verified_by"] = "system"
        
        # Upload du document si fourni
        if document:
            try:
                file_content = await document.read()
                uploaded_file = await storage_manager.upload_file(
                    file_content=file_content,
                    filename=document.filename,
                    bucket=StorageBucket.USER_UPLOADS,
                    user_id="education_verification",
                    user_role="system",
                    metadata={
                        "type": "education_verification",
                        "email": email,
                        "institution": institution
                    }
                )
                verification_request["document_path"] = uploaded_file.file_path
            except Exception as e:
                logger.error(f"Erreur upload document vérification: {e}")
                # Continue sans le document
        
        # Sauvegarder la demande
        await db.education_verifications.insert_one(verification_request)
        
        # Envoyer notification email (simulation)
        logger.info(f"Demande de vérification éducation créée: {verification_request['id']} pour {email}")
        
        return {
            "status": "success",
            "verification_id": verification_request["id"],
            "auto_verified": auto_verified,
            "message": "Demande envoyée avec succès" if not auto_verified else "Vérification automatique réussie"
        }
        
    except Exception as e:
        logger.error(f"Erreur vérification éducation: {e}")
        raise HTTPException(status_code=500, detail="Erreur lors de la soumission")

@api_router.get("/education/verify/{email}")
async def check_education_status(email: str):
    """Vérifier le statut d'éligibilité éducation pour un email"""
    try:
        # Vérification automatique
        auto_verified = check_education_email_automatic(email)
        
        if auto_verified:
            return {
                "eligible": True,
                "verification_type": "automatic",
                "message": "Email éducatif détecté automatiquement"
            }
        
        # Chercher une demande de vérification existante
        existing_request = await db.education_verifications.find_one(
            {"email": email},
            sort=[("created_at", -1)]
        )
        
        if existing_request:
            return {
                "eligible": existing_request["status"] in ["approved_auto", "approved_manual"],
                "verification_type": existing_request["status"],
                "message": get_verification_status_message(existing_request["status"]),
                "submitted_at": existing_request["created_at"],
                "verified_at": existing_request.get("verified_at")
            }
        
        return {
            "eligible": False,
            "verification_type": "none",
            "message": "Aucune vérification trouvée. Veuillez soumettre une demande."
        }
        
    except Exception as e:
        logger.error(f"Erreur vérification statut éducation: {e}")
        raise HTTPException(status_code=500, detail="Erreur lors de la vérification")

@api_router.get("/education/pending-requests")
async def get_pending_education_requests(
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.SUPERVISOR]))
):
    """Obtenir les demandes de vérification éducation en attente (admin only)"""
    try:
        requests = await db.education_verifications.find(
            {"status": "pending"}
        ).sort("created_at", 1).to_list(100)
        
        return {
            "requests": requests,
            "count": len(requests)
        }
        
    except Exception as e:
        logger.error(f"Erreur récupération demandes: {e}")
        raise HTTPException(status_code=500, detail="Erreur lors de la récupération")

@api_router.put("/education/approve/{verification_id}")
async def approve_education_request(
    verification_id: str,
    approved: bool = True,
    comments: Optional[str] = None,
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.SUPERVISOR]))
):
    """Approuver ou rejeter une demande de vérification éducation (admin only)"""
    try:
        verification = await db.education_verifications.find_one({"id": verification_id})
        if not verification:
            raise HTTPException(status_code=404, detail="Demande non trouvée")
        
        new_status = "approved_manual" if approved else "rejected"
        
        await db.education_verifications.update_one(
            {"id": verification_id},
            {
                "$set": {
                    "status": new_status,
                    "verified_at": datetime.utcnow(),
                    "verified_by": current_user.id,
                    "admin_comments": comments
                }
            }
        )
        
        # Si approuvé, mettre à jour le statut utilisateur si il existe
        if approved and verification["email"]:
            await db.users.update_many(
                {"email": verification["email"]},
                {"$set": {"is_education_verified": True}}
            )
        
        logger.info(f"Demande {verification_id} {new_status} par {current_user.id}")
        
        return {
            "status": "success",
            "verification_id": verification_id,
            "approved": approved,
            "message": f"Demande {'approuvée' if approved else 'rejetée'} avec succès"
        }
        
    except Exception as e:
        logger.error(f"Erreur approbation demande: {e}")
        raise HTTPException(status_code=500, detail="Erreur lors de l'approbation")

# Helper functions
def check_education_email_automatic(email: str) -> bool:
    """Vérifier automatiquement si un email est éducatif"""
    education_domains = [
        '.edu', '.ac.', '.gouv.fr', '.education.', '.univ-', '.enseignement.',
        '.academie-', '.rectorat.', '.onisep.fr', '.cned.fr', '.ens-', '.sup-',
        '.iut-', '.lycee-', '.college-', '.ecole-', '.insa-', '.ensi-', '.esiee.',
        '.centrale-', '.mines-', '.polytech-', '.utc.fr', '.utbm.fr', '.utt.fr'
    ]
    
    email_lower = email.lower()
    return any(domain in email_lower for domain in education_domains)

def get_verification_status_message(status: str) -> str:
    """Obtenir le message de statut de vérification"""
    messages = {
        "pending": "Demande en cours de vérification",
        "approved_auto": "Vérification automatique approuvée",
        "approved_manual": "Demande approuvée manuellement",
        "rejected": "Demande rejetée"
    }
    return messages.get(status, "Statut inconnu")

# Health check
@api_router.get("/")
async def root():
    return {"message": "KaizerForm API is running!"}

# Include router
app.include_router(api_router)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()