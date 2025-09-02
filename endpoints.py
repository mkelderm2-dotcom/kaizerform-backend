# Additional endpoints for EduVerse API

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from typing import List, Optional
from .server import *

# Posts endpoints
@api_router.post("/groups/{group_id}/posts", response_model=Post)
async def create_post(
    group_id: str,
    post_data: PostCreate,
    current_user: User = Depends(require_auth)
):
    """Create new post in group"""
    # Check if user is member of group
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
    
    if current_user.id not in group["members"] and not group["is_public"]:
        raise HTTPException(status_code=403, detail="Not a member of this group")
    
    posts = await db.posts.find({"group_id": group_id}).sort("created_at", -1).to_list(100)
    return [Post(**post) for post in posts]

@api_router.post("/posts/{post_id}/reactions")
async def add_reaction(
    post_id: str,
    emoji: str = Form(...),
    current_user: User = Depends(require_auth)
):
    """Add reaction to post"""
    post = await db.posts.find_one({"id": post_id})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Update reaction count
    await db.posts.update_one(
        {"id": post_id},
        {"$inc": {f"reactions.{emoji}": 1}}
    )
    return {"message": "Reaction added"}

# Comments endpoints
@api_router.post("/posts/{post_id}/comments", response_model=Comment)
async def create_comment(
    post_id: str,
    comment_data: CommentCreate,
    current_user: User = Depends(require_auth)
):
    """Create comment on post"""
    post = await db.posts.find_one({"id": post_id})
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    comment = Comment(
        **comment_data.dict(),
        post_id=post_id,
        user_id=current_user.id
    )
    await db.comments.insert_one(comment.dict())
    
    # Update post comment count
    await db.posts.update_one(
        {"id": post_id},
        {"$inc": {"comments_count": 1}}
    )
    
    return comment

@api_router.get("/posts/{post_id}/comments", response_model=List[Comment])
async def get_post_comments(post_id: str):
    """Get comments for post"""
    comments = await db.comments.find({"post_id": post_id}).sort("created_at", 1).to_list(100)
    return [Comment(**comment) for comment in comments]

# Reviews endpoints
@api_router.post("/courses/{course_id}/reviews", response_model=Review)
async def create_review(
    course_id: str,
    review_data: ReviewCreate,
    current_user: User = Depends(require_auth)
):
    """Create course review"""
    # Check if course exists
    course = await db.courses.find_one({"id": course_id})
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Check if user has purchased the course (for paid courses)
    if course["price"] > 0:
        purchase = await db.purchases.find_one({"course_id": course_id, "user_id": current_user.id})
        if not purchase:
            raise HTTPException(status_code=403, detail="Must purchase course to review")
    
    # Check if user already reviewed
    existing_review = await db.reviews.find_one({"course_id": course_id, "user_id": current_user.id})
    if existing_review:
        raise HTTPException(status_code=400, detail="Already reviewed this course")
    
    review = Review(
        **review_data.dict(),
        course_id=course_id,
        user_id=current_user.id
    )
    await db.reviews.insert_one(review.dict())
    
    # Update course rating
    reviews = await db.reviews.find({"course_id": course_id}).to_list(1000)
    avg_rating = sum(r["rating"] for r in reviews) / len(reviews)
    
    await db.courses.update_one(
        {"id": course_id},
        {
            "$set": {
                "rating_average": avg_rating,
                "rating_count": len(reviews)
            }
        }
    )
    
    return review

@api_router.get("/courses/{course_id}/reviews", response_model=List[Review])
async def get_course_reviews(course_id: str):
    """Get course reviews"""
    reviews = await db.reviews.find({"course_id": course_id}).sort("created_at", -1).to_list(100)
    return [Review(**review) for review in reviews]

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
        # Create Stripe PaymentIntent
        intent = stripe.PaymentIntent.create(
            amount=int(course["price"] * 100),  # Convert to cents
            currency='eur',
            metadata={
                'course_id': course_id,
                'user_id': current_user.id,
                'instructor_id': course["instructor_id"]
            }
        )
        
        return {
            "client_secret": intent.client_secret,
            "amount": course["price"]
        }
        
    except Exception as e:
        logger.error(f"Stripe error: {e}")
        raise HTTPException(status_code=500, detail="Payment processing error")

@api_router.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhooks"""
    payload = await request.body()
    sig_header = request.headers.get('stripe-signature')
    
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, os.environ.get('STRIPE_WEBHOOK_SECRET')
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    if event['type'] == 'payment_intent.succeeded':
        payment_intent = event['data']['object']
        
        # Create purchase record
        course_id = payment_intent.metadata['course_id']
        user_id = payment_intent.metadata['user_id']
        instructor_id = payment_intent.metadata['instructor_id']
        amount = payment_intent.amount / 100  # Convert back to euros
        
        platform_commission = amount * 0.3  # 30%
        instructor_earnings = amount * 0.7   # 70%
        
        purchase = Purchase(
            course_id=course_id,
            user_id=user_id,
            amount=amount,
            stripe_payment_intent_id=payment_intent.id,
            instructor_id=instructor_id,
            platform_commission=platform_commission,
            instructor_earnings=instructor_earnings
        )
        
        await db.purchases.insert_one(purchase.dict())
        
        # Update course sales count
        await db.courses.update_one(
            {"id": course_id},
            {"$inc": {"sales_count": 1}}
        )
    
    return {"status": "success"}

# Analytics endpoints
@api_router.get("/analytics/instructor")
async def get_instructor_analytics(
    current_user: User = Depends(require_role([UserRole.INSTRUCTOR, UserRole.ADMIN]))
):
    """Get instructor analytics"""
    # Get instructor's courses
    courses = await db.courses.find({"instructor_id": current_user.id}).to_list(1000)
    course_ids = [course["id"] for course in courses]
    
    # Get purchases for instructor's courses
    purchases = await db.purchases.find({"course_id": {"$in": course_ids}}).to_list(1000)
    
    total_earnings = sum(p["instructor_earnings"] for p in purchases)
    total_sales = len(purchases)
    
    # Monthly earnings
    from collections import defaultdict
    monthly_earnings = defaultdict(float)
    for purchase in purchases:
        month = purchase["created_at"].strftime("%Y-%m")
        monthly_earnings[month] += purchase["instructor_earnings"]
    
    return {
        "total_earnings": total_earnings,
        "total_sales": total_sales,
        "total_courses": len(courses),
        "monthly_earnings": dict(monthly_earnings),
        "courses": [
            {
                "id": course["id"],
                "title": course["title"],
                "sales": course["sales_count"],
                "rating": course["rating_average"]
            }
            for course in courses
        ]
    }

# File upload endpoint
@api_router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(require_auth)
):
    """Upload file"""
    # Check file size limits based on subscription
    limits = {
        SubscriptionPlan.FREE: 1024 * 1024 * 1024,  # 1GB
        SubscriptionPlan.STANDARD: 20 * 1024 * 1024 * 1024,  # 20GB
        SubscriptionPlan.PRO: 200 * 1024 * 1024 * 1024,  # 200GB
        SubscriptionPlan.EDUCATION_PRO: 200 * 1024 * 1024 * 1024,  # 200GB
    }
    
    user_limit = limits.get(current_user.subscription_plan, limits[SubscriptionPlan.FREE])
    
    if current_user.storage_used + file.size > user_limit:
        raise HTTPException(status_code=413, detail="Storage limit exceeded")
    
    # Save file
    file_id = str(uuid.uuid4())
    file_path = f"/app/uploads/{file_id}_{file.filename}"
    
    async with aiofiles.open(file_path, 'wb') as f:
        content = await file.read()
        await f.write(content)
    
    # Update user storage
    await db.users.update_one(
        {"id": current_user.id},
        {"$inc": {"storage_used": file.size}}
    )
    
    return {
        "file_id": file_id,
        "filename": file.filename,
        "size": file.size,
        "url": f"/api/files/{file_id}"
    }

# Blog endpoints
@api_router.get("/blog", response_model=List[BlogPost])
async def get_blog_posts():
    """Get published blog posts"""
    posts = await db.blog_posts.find({"is_published": True}).sort("created_at", -1).to_list(100)
    return [BlogPost(**post) for post in posts]

@api_router.get("/blog/{slug}", response_model=BlogPost)
async def get_blog_post(slug: str):
    """Get blog post by slug"""
    post = await db.blog_posts.find_one({"slug": slug, "is_published": True})
    if not post:
        raise HTTPException(status_code=404, detail="Blog post not found")
    return BlogPost(**post)

# Education verification endpoint
@api_router.post("/verify-education")
async def verify_education_email(
    email: EmailStr,
    current_user: User = Depends(require_auth)
):
    """Verify education email for discounts"""
    education_domains = [
        '.edu', '.ac.', '.gouv.fr', '.education.', '.univ-', '.enseignement.',
        '.academie-', '.rectorat.', '.onisep.fr', '.cned.fr'
    ]
    
    is_education = any(domain in email.lower() for domain in education_domains)
    
    if is_education:
        await db.users.update_one(
            {"id": current_user.id},
            {"$set": {"is_education_verified": True}}
        )
        return {"verified": True, "message": "Education email verified"}
    else:
        # Manual verification needed
        return {"verified": False, "message": "Manual verification required"}