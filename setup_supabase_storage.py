#!/usr/bin/env python3
"""
Script de configuration Supabase Storage pour KaizerForm
Créer les buckets et politiques RLS
"""
import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

def setup_supabase_storage():
    """Configurer Supabase Storage pour KaizerForm"""
    
    supabase_url = os.environ.get('SUPABASE_URL', 'https://demo.supabase.co')
    service_key = os.environ.get('SUPABASE_SERVICE_KEY', 'demo_service_key')
    
    if service_key == 'demo_service_key':
        print("⚠️  Clés Supabase de démo détectées. Configurez SUPABASE_URL et SUPABASE_SERVICE_KEY dans .env")
        return show_setup_instructions()
    
    # Client admin pour configuration
    supabase = create_client(supabase_url, service_key)
    
    print("🏗️ Configuration Supabase Storage pour KaizerForm")
    print("=" * 60)
    
    # Buckets à créer
    buckets_config = [
        {
            'id': 'course-content',
            'name': 'Course Content',
            'public': True,
            'file_size_limit': 50 * 1024 * 1024,  # 50MB
            'allowed_mime_types': ['image/jpeg', 'image/png', 'image/webp', 'application/pdf', 'video/mp4']
        },
        {
            'id': 'user-uploads',
            'name': 'User Uploads',
            'public': False,
            'file_size_limit': 20 * 1024 * 1024,  # 20MB
            'allowed_mime_types': ['image/jpeg', 'image/png', 'image/webp', 'application/pdf']
        },
        {
            'id': 'group-files',
            'name': 'Group Files',
            'public': False,
            'file_size_limit': 10 * 1024 * 1024,  # 10MB
            'allowed_mime_types': ['image/jpeg', 'image/png', 'application/pdf', 'application/msword']
        },
        {
            'id': 'blog-images',
            'name': 'Blog Images',
            'public': True,
            'file_size_limit': 5 * 1024 * 1024,  # 5MB
            'allowed_mime_types': ['image/jpeg', 'image/png', 'image/webp']
        }
    ]
    
    created_buckets = []
    
    # Créer les buckets
    for bucket_config in buckets_config:
        try:
            print(f"\n📦 Création du bucket: {bucket_config['name']}")
            
            response = supabase.storage.create_bucket(
                bucket_config['id'],
                {
                    'public': bucket_config['public'],
                    'file_size_limit': bucket_config['file_size_limit'],
                    'allowed_mime_types': bucket_config['allowed_mime_types']
                }
            )
            
            if hasattr(response, 'error') and response.error:
                if 'already exists' in str(response.error):
                    print(f"✅ Bucket {bucket_config['id']} existe déjà")
                else:
                    print(f"❌ Erreur création bucket: {response.error}")
                    continue
            else:
                print(f"✅ Bucket {bucket_config['id']} créé avec succès")
            
            created_buckets.append(bucket_config['id'])
            
        except Exception as e:
            print(f"❌ Erreur bucket {bucket_config['id']}: {e}")
    
    # Créer les politiques RLS
    if created_buckets:
        print(f"\n🔐 Configuration des politiques RLS")
        create_rls_policies(supabase, created_buckets)
    
    print(f"\n🎉 Configuration Supabase Storage terminée!")
    print(f"✅ Buckets configurés: {len(created_buckets)}")
    print(f"🔗 URL Supabase: {supabase_url}")
    
    return True

def create_rls_policies(supabase, buckets):
    """Créer les politiques RLS pour les buckets"""
    
    # Note: Les politiques RLS pour Storage sont gérées différemment
    # Elles doivent être créées via SQL dans le dashboard Supabase
    
    print("\n📋 Politiques RLS à créer manuellement dans Supabase Dashboard:")
    print("-" * 50)
    
    sql_policies = """
-- Politiques pour course-content (public)
CREATE POLICY "Public read access for course content" ON storage.objects
FOR SELECT USING (bucket_id = 'course-content');

CREATE POLICY "Instructors can upload course content" ON storage.objects
FOR INSERT WITH CHECK (
    bucket_id = 'course-content' 
    AND (auth.jwt() ->> 'role' = 'instructor' OR auth.jwt() ->> 'role' = 'admin')
);

CREATE POLICY "Instructors can update their course content" ON storage.objects
FOR UPDATE USING (
    bucket_id = 'course-content'
    AND (auth.jwt() ->> 'role' = 'instructor' OR auth.jwt() ->> 'role' = 'admin')
);

-- Politiques pour user-uploads (privé)
CREATE POLICY "Users can read their own uploads" ON storage.objects
FOR SELECT USING (
    bucket_id = 'user-uploads'
    AND (storage.foldername(name))[1] = (auth.jwt() ->> 'sub')
);

CREATE POLICY "Users can upload to their folder" ON storage.objects
FOR INSERT WITH CHECK (
    bucket_id = 'user-uploads'
    AND (storage.foldername(name))[1] = (auth.jwt() ->> 'sub')
);

-- Politiques pour group-files
CREATE POLICY "Group members can read group files" ON storage.objects
FOR SELECT USING (bucket_id = 'group-files');

CREATE POLICY "Authenticated users can upload group files" ON storage.objects
FOR INSERT WITH CHECK (
    bucket_id = 'group-files'
    AND auth.role() = 'authenticated'
);

-- Politiques pour blog-images (public)
CREATE POLICY "Public read for blog images" ON storage.objects
FOR SELECT USING (bucket_id = 'blog-images');

CREATE POLICY "Editors can upload blog images" ON storage.objects
FOR INSERT WITH CHECK (
    bucket_id = 'blog-images'
    AND (auth.jwt() ->> 'role' IN ('instructor', 'admin', 'supervisor'))
);
"""
    
    print(sql_policies)
    print("\n📝 Instructions:")
    print("1. Aller dans Supabase Dashboard > SQL Editor")
    print("2. Copier-coller le SQL ci-dessus")
    print("3. Exécuter les requêtes")
    print("4. Vérifier que les politiques sont actives dans Storage > Policies")

def show_setup_instructions():
    """Afficher les instructions de configuration"""
    print("\n🚀 Instructions de configuration Supabase")
    print("=" * 50)
    
    print("\n1. 📝 Créer un projet Supabase:")
    print("   - Aller sur https://supabase.com")
    print("   - Créer un nouveau projet")
    print("   - Noter l'URL du projet et les clés API")
    
    print("\n2. 🔧 Configurer les variables d'environnement:")
    print("   SUPABASE_URL=https://your-project.supabase.co")
    print("   SUPABASE_KEY=your-anon-key")
    print("   SUPABASE_SERVICE_KEY=your-service-role-key")
    
    print("\n3. 🏗️ Relancer ce script:")
    print("   python setup_supabase_storage.py")
    
    print("\n4. 📊 Configuration recommandée:")
    print("   - Activer RLS sur tous les buckets")
    print("   - Configurer CORS pour votre domaine")
    print("   - Limiter les types de fichiers autorisés")
    
    return False

def test_supabase_connection():
    """Tester la connexion Supabase"""
    print("\n🧪 Test de connexion Supabase...")
    
    try:
        supabase_url = os.environ.get('SUPABASE_URL')
        service_key = os.environ.get('SUPABASE_SERVICE_KEY')
        
        if not supabase_url or not service_key:
            print("❌ Variables d'environnement manquantes")
            return False
        
        supabase = create_client(supabase_url, service_key)
        
        # Test simple - lister les buckets
        response = supabase.storage.list_buckets()
        
        if hasattr(response, 'error') and response.error:
            print(f"❌ Erreur connexion: {response.error}")
            return False
        
        print(f"✅ Connexion réussie!")
        print(f"📦 Buckets existants: {len(response) if response else 0}")
        
        for bucket in (response or []):
            print(f"   - {bucket['name']} (public: {bucket.get('public', False)})")
        
        return True
        
    except Exception as e:
        print(f"❌ Erreur de connexion: {e}")
        return False

def main():
    """Fonction principale"""
    print("🚀 Configuration Supabase Storage pour KaizerForm")
    print("=" * 60)
    
    # Tester la connexion
    if not test_supabase_connection():
        return show_setup_instructions()
    
    # Demander confirmation
    confirm = input("\n❓ Procéder à la configuration des buckets? (y/N): ")
    if confirm.lower() != 'y':
        print("Configuration annulée.")
        return
    
    # Configurer le storage
    success = setup_supabase_storage()
    
    if success:
        print("\n💡 Prochaines étapes:")
        print("   1. Configurer les politiques RLS (voir SQL ci-dessus)")
        print("   2. Tester l'upload depuis l'application")
        print("   3. Configurer les limites de quotas par utilisateur")
        print("   4. Activer les webhooks Supabase si nécessaire")

if __name__ == "__main__":
    main()