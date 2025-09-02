#!/usr/bin/env python3
"""
Script pour créer des données de démonstration pour KaizerForm
"""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime
import uuid

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

async def create_demo_data():
    # MongoDB connection
    mongo_url = os.environ['MONGO_URL']
    client = AsyncIOMotorClient(mongo_url)
    db = client[os.environ.get('DB_NAME', 'kaizerform')]
    
    # Clear existing data
    await db.users.delete_many({})
    await db.courses.delete_many({})
    await db.groups.delete_many({})
    await db.posts.delete_many({})
    await db.blog_posts.delete_many({})
    
    print("Creating demo data...")
    
    # Create demo users
    users = [
        {
            "id": str(uuid.uuid4()),
            "email": "prof.martin@univ-paris.fr",
            "name": "Professeur Martin",
            "role": "instructor",
            "subscription_plan": "education_pro",
            "is_education_verified": True,
            "created_at": datetime.utcnow(),
            "storage_used": 0
        },
        {
            "id": str(uuid.uuid4()),
            "email": "sophie.admin@kaizerform.com",
            "name": "Sophie Administratrice",
            "role": "admin",
            "subscription_plan": "pro",
            "is_education_verified": False,
            "created_at": datetime.utcnow(),
            "storage_used": 0
        },
        {
            "id": str(uuid.uuid4()),
            "email": "etudiant@student.fr",
            "name": "Alex Étudiant",
            "role": "student",
            "subscription_plan": "standard",
            "is_education_verified": False,
            "created_at": datetime.utcnow(),
            "storage_used": 0
        }
    ]
    
    await db.users.insert_many(users)
    print(f"✓ Created {len(users)} demo users")
    
    # Create demo courses
    instructor_id = users[0]["id"]  # Prof Martin
    courses = [
        {
            "id": str(uuid.uuid4()),
            "title": "Python pour l'Intelligence Artificielle",
            "description": "Apprenez Python et ses applications en IA avec des projets pratiques. Ce cours couvre NumPy, Pandas, Scikit-learn et TensorFlow.",
            "instructor_id": instructor_id,
            "price": 99.0,
            "status": "published",
            "tags": ["python", "ia", "machine-learning"],
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "sales_count": 15,
            "rating_average": 4.8,
            "rating_count": 12
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Développement Web avec React",
            "description": "Maîtrisez React.js et créez des applications web modernes. Hooks, Context API, Router et bonnes pratiques inclus.",
            "instructor_id": instructor_id,
            "price": 79.0,
            "status": "published",
            "tags": ["react", "javascript", "web"],
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "sales_count": 23,
            "rating_average": 4.6,
            "rating_count": 18
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Introduction à la Data Science",
            "description": "Découvrez la science des données avec Python. Analyse, visualisation et modélisation statistique pour débutants.",
            "instructor_id": instructor_id,
            "price": 0.0,  # Free course
            "status": "published",
            "tags": ["data-science", "python", "statistiques"],
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "sales_count": 0,
            "rating_average": 4.9,
            "rating_count": 25
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Cybersécurité Avancée",
            "description": "Techniques avancées de sécurité informatique, ethical hacking et protection des systèmes d'information.",
            "instructor_id": instructor_id,
            "price": 149.0,
            "status": "published",
            "tags": ["cybersécurité", "hacking", "sécurité"],
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "sales_count": 8,
            "rating_average": 4.7,
            "rating_count": 6
        }
    ]
    
    await db.courses.insert_many(courses)
    print(f"✓ Created {len(courses)} demo courses")
    
    # Create demo groups
    groups = [
        {
            "id": str(uuid.uuid4()),
            "name": "Club Python 🐍",
            "description": "Communauté d'entraide pour les développeurs Python. Partagez vos projets, posez vos questions !",
            "owner_id": instructor_id,
            "members": [instructor_id, users[2]["id"]],
            "is_public": True,
            "created_at": datetime.utcnow()
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Projets Data Science",
            "description": "Groupe de travail collaboratif sur des projets de data science. Datasets, notebooks et analyses partagés.",
            "owner_id": instructor_id,
            "members": [instructor_id, users[1]["id"], users[2]["id"]],
            "is_public": True,
            "created_at": datetime.utcnow()
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Veille Technologique",
            "description": "Partage d'articles, actualités et découvertes tech. Restons à jour ensemble !",
            "owner_id": users[1]["id"],
            "members": [users[1]["id"], instructor_id],
            "is_public": True,
            "created_at": datetime.utcnow()
        }
    ]
    
    await db.groups.insert_many(groups)
    print(f"✓ Created {len(groups)} demo groups")
    
    # Create demo posts
    posts = [
        {
            "id": str(uuid.uuid4()),
            "group_id": groups[0]["id"],
            "user_id": instructor_id,
            "content": "Salut tout le monde ! 👋 Bienvenue dans le Club Python. N'hésitez pas à partager vos projets et poser vos questions. #python #apprentissage",
            "post_type": "text",
            "hashtags": ["python", "apprentissage"],
            "created_at": datetime.utcnow(),
            "reactions": {"👍": 5, "❤️": 2},
            "comments_count": 3
        },
        {
            "id": str(uuid.uuid4()),
            "group_id": groups[1]["id"],
            "user_id": users[2]["id"],
            "content": "Je travaille sur un projet d'analyse de sentiment avec #nltk et #pandas. Quelqu'un a des ressources à recommander ? 🤔",
            "post_type": "text",
            "hashtags": ["nltk", "pandas"],
            "created_at": datetime.utcnow(),
            "reactions": {"👍": 3, "🤔": 1},
            "comments_count": 2
        },
        {
            "id": str(uuid.uuid4()),
            "group_id": groups[2]["id"],
            "user_id": users[1]["id"],
            "content": "Article intéressant sur les dernières tendances en #IA et #MachineLearning. Les transformers changent vraiment la donne ! 🚀",
            "post_type": "text",
            "hashtags": ["ia", "machinelearning"],
            "created_at": datetime.utcnow(),
            "reactions": {"🚀": 4, "👍": 6},
            "comments_count": 1
        }
    ]
    
    await db.posts.insert_many(posts)
    print(f"✓ Created {len(posts)} demo posts")
    
    # Create demo blog posts
    blog_posts = [
        {
            "id": str(uuid.uuid4()),
            "title": "Les nouvelles tendances de l'e-learning en 2025",
            "content": """L'apprentissage en ligne continue d'évoluer rapidement. Voici les principales tendances que nous observons en 2025 :

## 1. Intelligence Artificielle Personnalisée
L'IA permet désormais de créer des parcours d'apprentissage sur mesure pour chaque apprenant, s'adaptant à son rythme et à ses préférences.

## 2. Réalité Virtuelle et Augmentée
Les technologies immersives transforment l'expérience d'apprentissage, particulièrement dans les domaines techniques et scientifiques.

## 3. Micro-learning
Les formations courtes et ciblées gagnent en popularité, permettant un apprentissage flexible et efficace.

## 4. Apprentissage Collaboratif
Les plateformes comme KaizerForm mettent l'accent sur la collaboration et l'entraide entre apprenants.

## Conclusion
L'avenir de l'éducation est digital, personnalisé et collaboratif. KaizerForm s'inscrit pleinement dans cette vision.""",
            "author_id": users[1]["id"],
            "slug": "tendances-elearning-2025",
            "excerpt": "Découvrez comment l'intelligence artificielle et la réalité virtuelle transforment l'éducation en ligne en 2025.",
            "tags": ["e-learning", "ia", "tendances", "education"],
            "is_published": True,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Comment créer un groupe collaboratif efficace sur KaizerForm",
            "content": """Créer un groupe collaboratif sur KaizerForm qui fonctionne vraiment nécessite de suivre quelques bonnes pratiques.

## 1. Définir des objectifs clairs
Avant de créer votre groupe, définissez précisément :
- Le public cible
- Les objectifs d'apprentissage
- Le niveau requis

## 2. Créer une atmosphère bienveillante
- Accueillez chaleureusement les nouveaux membres
- Encouragez les questions, même basiques
- Célébrez les succès de chacun

## 3. Animer régulièrement
- Publiez du contenu régulièrement
- Posez des questions pour stimuler les échanges
- Partagez des ressources utiles

## 4. Utiliser les hashtags efficacement
Les hashtags permettent d'organiser les discussions :
- #question pour les demandes d'aide
- #ressource pour les partages utiles
- #projet pour les réalisations

## 5. Encourager la participation
- Répondez rapidement aux questions
- Mettez en avant les contributions intéressantes
- Créez des défis ou projets communs

Suivez ces conseils et votre groupe deviendra rapidement une communauté d'apprentissage active et enrichissante !""",
            "author_id": instructor_id,
            "slug": "creer-groupe-collaboratif-efficace",
            "excerpt": "Guide pratique pour optimiser le travail en équipe avec les outils collaboratifs de KaizerForm.",
            "tags": ["collaboration", "groupes", "conseils", "communauté"],
            "is_published": True,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
    ]
    
    await db.blog_posts.insert_many(blog_posts)
    print(f"✓ Created {len(blog_posts)} demo blog posts")
    
    client.close()
    print("\n🎉 Demo data created successfully!")
    print("\nDemo users created:")
    for user in users:
        print(f"  - {user['name']} ({user['email']}) - Role: {user['role']}")
    
    print(f"\nDemo courses: {len(courses)} courses created")
    print(f"Demo groups: {len(groups)} groups created")
    print(f"Demo posts: {len(posts)} posts created")
    print(f"Demo blog posts: {len(blog_posts)} articles created")

if __name__ == "__main__":
    asyncio.run(create_demo_data())