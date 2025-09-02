#!/usr/bin/env python3
"""
KaizerForm Supabase Storage Integration
Gestion des uploads avec RLS (Row Level Security) par rôle
"""
import os
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel
from enum import Enum
import logging

# Import optionnel de magic pour la détection de type MIME
try:
    import magic
    MAGIC_AVAILABLE = True
except ImportError:
    MAGIC_AVAILABLE = False
    print("⚠️ python-magic non disponible, utilisation de la détection basique de type MIME")

# Import optionnel de Supabase
try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False
    print("⚠️ Supabase client non disponible, mode démo activé")

logger = logging.getLogger(__name__)

class StorageBucket(str, Enum):
    COURSE_CONTENT = "course-content"
    USER_UPLOADS = "user-uploads"
    GROUP_FILES = "group-files"
    BLOG_IMAGES = "blog-images"

class FileType(str, Enum):
    IMAGE = "image"
    PDF = "pdf"
    DOCUMENT = "document"
    VIDEO = "video"
    AUDIO = "audio"

class UploadedFile(BaseModel):
    id: str
    bucket: StorageBucket
    file_path: str
    file_name: str
    file_type: FileType
    file_size: int
    mime_type: str
    uploaded_by: str
    upload_date: datetime
    public_url: Optional[str] = None
    metadata: Dict[str, Any] = {}

class SupabaseStorageManager:
    def __init__(self):
        self.supabase_url = os.environ.get('SUPABASE_URL', 'https://demo.supabase.co')
        self.supabase_key = os.environ.get('SUPABASE_KEY', 'demo_key')
        self.service_key = os.environ.get('SUPABASE_SERVICE_KEY', 'demo_service_key')
        
        # Mode démo si Supabase n'est pas disponible ou configuré
        self.demo_mode = (
            not SUPABASE_AVAILABLE or 
            self.supabase_url == 'https://demo.supabase.co' or
            self.supabase_key == 'demo_key'
        )
        
        if not self.demo_mode:
            # Client avec clé anonyme (respecte RLS)
            self.client: Client = create_client(self.supabase_url, self.supabase_key)
            
            # Client admin (bypass RLS pour certaines opérations)
            self.admin_client: Client = create_client(self.supabase_url, self.service_key)
        else:
            logger.info("Mode démo Supabase Storage activé")
            self.client = None
            self.admin_client = None
        
        # Configuration des types de fichiers
        self.allowed_types = {
            FileType.IMAGE: ['image/jpeg', 'image/png', 'image/webp', 'image/gif'],
            FileType.PDF: ['application/pdf'],
            FileType.DOCUMENT: ['application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
            FileType.VIDEO: ['video/mp4', 'video/webm', 'video/quicktime'],
            FileType.AUDIO: ['audio/mpeg', 'audio/wav', 'audio/ogg']
        }
        
        # Limites de taille par type (en bytes)
        self.size_limits = {
            FileType.IMAGE: 10 * 1024 * 1024,    # 10MB
            FileType.PDF: 50 * 1024 * 1024,      # 50MB
            FileType.DOCUMENT: 20 * 1024 * 1024, # 20MB
            FileType.VIDEO: 500 * 1024 * 1024,   # 500MB
            FileType.AUDIO: 100 * 1024 * 1024    # 100MB
        }

    def detect_file_type(self, file_content: bytes, filename: str) -> tuple[FileType, str]:
        """Détecter le type de fichier et MIME type"""
        mime_type = None
        
        # Essayer avec python-magic si disponible
        if MAGIC_AVAILABLE:
            try:
                mime_type = magic.from_buffer(file_content, mime=True)
            except:
                pass
        
        # Fallback basé sur l'extension si magic n'est pas disponible
        if not mime_type:
            ext = filename.lower().split('.')[-1]
            mime_map = {
                'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png',
                'webp': 'image/webp', 'gif': 'image/gif',
                'pdf': 'application/pdf',
                'doc': 'application/msword', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                'mp4': 'video/mp4', 'webm': 'video/webm', 'mov': 'video/quicktime',
                'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'ogg': 'audio/ogg'
            }
            mime_type = mime_map.get(ext, 'application/octet-stream')
        
        # Déterminer le type de fichier
        for file_type, mime_types in self.allowed_types.items():
            if mime_type in mime_types:
                return file_type, mime_type
        
        raise ValueError(f"Type de fichier non supporté: {mime_type}")

    def validate_file(self, file_content: bytes, filename: str, file_type: FileType) -> None:
        """Valider un fichier avant upload"""
        file_size = len(file_content)
        
        # Vérifier la taille
        if file_size > self.size_limits.get(file_type, 10 * 1024 * 1024):
            max_size_mb = self.size_limits.get(file_type, 10 * 1024 * 1024) / (1024 * 1024)
            raise ValueError(f"Fichier trop volumineux. Maximum: {max_size_mb}MB")
        
        # Vérifier le type MIME
        detected_type, mime_type = self.detect_file_type(file_content, filename)
        if detected_type != file_type:
            raise ValueError(f"Type de fichier incorrect. Attendu: {file_type}, détecté: {detected_type}")

    def generate_file_path(self, bucket: StorageBucket, user_id: str, filename: str, 
                          context_id: Optional[str] = None) -> str:
        """Générer un chemin de fichier structuré"""
        file_id = str(uuid.uuid4())
        ext = filename.split('.')[-1].lower()
        
        if bucket == StorageBucket.USER_UPLOADS:
            return f"users/{user_id}/{file_id}.{ext}"
        elif bucket == StorageBucket.COURSE_CONTENT:
            course_id = context_id or "general"
            return f"courses/{course_id}/content/{file_id}.{ext}"
        elif bucket == StorageBucket.GROUP_FILES:
            group_id = context_id or "general"
            return f"groups/{group_id}/files/{file_id}.{ext}"
        elif bucket == StorageBucket.BLOG_IMAGES:
            return f"blog/images/{file_id}.{ext}"
        else:
            return f"misc/{file_id}.{ext}"

    async def upload_file(self, file_content: bytes, filename: str, bucket: StorageBucket,
                         user_id: str, user_role: str, context_id: Optional[str] = None,
                         metadata: Optional[Dict[str, Any]] = None) -> UploadedFile:
        """Upload un fichier avec vérification des permissions"""
        
        # Détecter et valider le fichier
        file_type, mime_type = self.detect_file_type(file_content, filename)
        self.validate_file(file_content, filename, file_type)
        
        # Vérifier les permissions d'upload
        self._check_upload_permission(bucket, user_role, context_id)
        
        # Générer le chemin de fichier
        file_path = self.generate_file_path(bucket, user_id, filename, context_id)
        
        # Mode démo : simuler l'upload sans vraiment l'envoyer à Supabase
        if self.demo_mode:
            logger.info(f"Mode démo - Simulation upload: {file_path}")
            
            # Créer l'objet UploadedFile de démo
            uploaded_file = UploadedFile(
                id=str(uuid.uuid4()),
                bucket=bucket,
                file_path=file_path,
                file_name=filename,
                file_type=file_type,
                file_size=len(file_content),
                mime_type=mime_type,
                uploaded_by=user_id,
                upload_date=datetime.utcnow(),
                public_url=f"https://demo.supabase.co/storage/v1/object/public/{bucket.value}/{file_path}",
                metadata=metadata or {}
            )
            
            logger.info(f"Fichier simulé uploadé avec succès: {file_path} par {user_id}")
            return uploaded_file
        
        try:
            # Upload vers Supabase Storage (mode production)
            response = self.client.storage.from_(bucket.value).upload(
                file_path, file_content,
                file_options={
                    "content-type": mime_type,
                    "upsert": False
                }
            )
            
            if hasattr(response, 'error') and response.error:
                raise Exception(f"Erreur upload Supabase: {response.error}")
            
            # Générer l'URL publique si le bucket est public
            public_url = None
            if bucket in [StorageBucket.BLOG_IMAGES, StorageBucket.COURSE_CONTENT]:
                public_url = self.client.storage.from_(bucket.value).get_public_url(file_path)
            
            # Créer l'objet UploadedFile
            uploaded_file = UploadedFile(
                id=str(uuid.uuid4()),
                bucket=bucket,
                file_path=file_path,
                file_name=filename,
                file_type=file_type,
                file_size=len(file_content),
                mime_type=mime_type,
                uploaded_by=user_id,
                upload_date=datetime.utcnow(),
                public_url=public_url,
                metadata=metadata or {}
            )
            
            logger.info(f"Fichier uploadé avec succès: {file_path} par {user_id}")
            return uploaded_file
            
        except Exception as e:
            logger.error(f"Erreur lors de l'upload: {e}")
            raise Exception(f"Échec de l'upload: {str(e)}")

    def _check_upload_permission(self, bucket: StorageBucket, user_role: str, context_id: Optional[str]) -> None:
        """Vérifier les permissions d'upload selon le rôle"""
        
        if user_role in ['admin', 'supervisor']:
            return  # Accès complet
        
        if bucket == StorageBucket.USER_UPLOADS:
            return  # Tous les utilisateurs connectés peuvent uploader dans leur espace
        
        if bucket == StorageBucket.COURSE_CONTENT and user_role == 'instructor':
            return  # Les instructeurs peuvent uploader du contenu de cours
        
        if bucket == StorageBucket.GROUP_FILES:
            return  # Membres de groupes peuvent uploader (vérification plus fine à faire)
        
        if bucket == StorageBucket.BLOG_IMAGES and user_role in ['instructor', 'admin', 'supervisor']:
            return  # Contenu de blog pour les rôles avancés
        
        raise PermissionError(f"Permission refusée pour upload dans {bucket} avec rôle {user_role}")

    async def get_file_url(self, bucket: StorageBucket, file_path: str, 
                          user_id: str, user_role: str, expires_in: int = 3600) -> str:
        """Obtenir l'URL d'accès à un fichier"""
        
        # Vérifier les permissions de lecture
        self._check_read_permission(bucket, file_path, user_id, user_role)
        
        # Mode démo
        if self.demo_mode:
            return f"https://demo.supabase.co/storage/v1/object/public/{bucket.value}/{file_path}?expires_in={expires_in}"
        
        # Si le bucket est public, retourner l'URL publique
        if bucket in [StorageBucket.BLOG_IMAGES, StorageBucket.COURSE_CONTENT]:
            return self.client.storage.from_(bucket.value).get_public_url(file_path)
        
        # Sinon, générer une URL signée temporaire
        response = self.client.storage.from_(bucket.value).create_signed_url(
            file_path, expires_in
        )
        
        if hasattr(response, 'error') and response.error:
            raise Exception(f"Erreur génération URL: {response.error}")
        
        return response['signedURL']

    async def delete_file(self, bucket: StorageBucket, file_path: str,
                         user_id: str, user_role: str) -> bool:
        """Supprimer un fichier"""
        
        # Vérifier les permissions de suppression
        self._check_delete_permission(bucket, file_path, user_id, user_role)
        
        # Mode démo
        if self.demo_mode:
            logger.info(f"Mode démo - Simulation suppression: {file_path}")
            return True
        
        try:
            response = self.client.storage.from_(bucket.value).remove([file_path])
            
            if hasattr(response, 'error') and response.error:
                raise Exception(f"Erreur suppression: {response.error}")
            
            logger.info(f"Fichier supprimé: {file_path} par {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Erreur lors de la suppression: {e}")
            raise Exception(f"Échec de la suppression: {str(e)}")

    async def list_user_files(self, bucket: StorageBucket, user_id: str,
                             limit: int = 50) -> List[Dict[str, Any]]:
        """Lister les fichiers d'un utilisateur"""
        
        # Mode démo
        if self.demo_mode:
            return [
                {
                    "name": "demo_file_1.jpg",
                    "size": 12345,
                    "created_at": datetime.utcnow().isoformat(),
                    "updated_at": datetime.utcnow().isoformat()
                },
                {
                    "name": "demo_document.pdf", 
                    "size": 67890,
                    "created_at": datetime.utcnow().isoformat(),
                    "updated_at": datetime.utcnow().isoformat()
                }
            ]
        
        try:
            if bucket == StorageBucket.USER_UPLOADS:
                prefix = f"users/{user_id}/"
            else:
                prefix = None
            
            response = self.client.storage.from_(bucket.value).list(
                path=prefix,
                limit=limit
            )
            
            if hasattr(response, 'error') and response.error:
                raise Exception(f"Erreur listing: {response.error}")
            
            return response
            
        except Exception as e:
            logger.error(f"Erreur lors du listing: {e}")
            return []

    def get_storage_usage(self, user_id: str) -> Dict[str, int]:
        """Calculer l'utilisation de stockage d'un utilisateur"""
        
        # Mode démo
        if self.demo_mode:
            return {
                'total_size': 5 * 1024 * 1024,  # 5MB demo
                'file_count': 3,
                'total_size_mb': 5.0
            }
        
        try:
            files = self.list_user_files(StorageBucket.USER_UPLOADS, user_id, limit=1000)
            
            total_size = 0
            file_count = 0
            
            for file in files:
                if 'size' in file:
                    total_size += file['size']
                    file_count += 1
            
            return {
                'total_size': total_size,
                'file_count': file_count,
                'total_size_mb': round(total_size / (1024 * 1024), 2)
            }
            
        except Exception as e:
            logger.error(f"Erreur calcul usage: {e}")
            return {'total_size': 0, 'file_count': 0, 'total_size_mb': 0}

    def _check_read_permission(self, bucket: StorageBucket, file_path: str,
                              user_id: str, user_role: str) -> None:
        """Vérifier les permissions de lecture"""
        
        if user_role in ['admin', 'supervisor']:
            return  # Accès complet
        
        if bucket == StorageBucket.USER_UPLOADS:
            # Vérifier que l'utilisateur accède à ses propres fichiers
            if not file_path.startswith(f"users/{user_id}/"):
                raise PermissionError("Accès refusé: fichiers d'un autre utilisateur")
        
        if bucket == StorageBucket.COURSE_CONTENT:
            return  # Contenu de cours généralement accessible
        
        if bucket == StorageBucket.BLOG_IMAGES:
            return  # Images de blog publiques

    def _check_delete_permission(self, bucket: StorageBucket, file_path: str,
                                user_id: str, user_role: str) -> None:
        """Vérifier les permissions de suppression"""
        
        if user_role in ['admin', 'supervisor']:
            return  # Accès complet
        
        if bucket == StorageBucket.USER_UPLOADS:
            # L'utilisateur ne peut supprimer que ses propres fichiers
            if not file_path.startswith(f"users/{user_id}/"):
                raise PermissionError("Permission refusée: fichiers d'un autre utilisateur")
        
        if bucket == StorageBucket.COURSE_CONTENT and user_role == 'instructor':
            # Vérifier que l'instructeur supprime ses propres cours (logique à affiner)
            return
        
        raise PermissionError(f"Permission refusée pour suppression dans {bucket}")

# Instance globale
storage_manager = SupabaseStorageManager()