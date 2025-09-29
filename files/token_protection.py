"""
Token protection system for secure media access in MediaCMS
"""
import os
import uuid
import hashlib
from datetime import datetime, timedelta
from django.conf import settings
from django.core.cache import cache
from django.db import models
from django.utils import timezone


class TokenManager:
    """Manager for secure token-based access to protected media"""
    
    def __init__(self):
        self.token_expiry_hours = getattr(settings, 'TOKEN_EXPIRY_HOURS', 24)
        self.cache_prefix = "media_token_"
    
    def generate_secure_token(self, media_friendly_token, user_id=None, permissions=None):
        """Generate a secure access token for media with permissions"""
        # Create unique token components
        token_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat()
        
        # Build token data
        token_data = f"{media_friendly_token}:{user_id or 'anonymous'}:{timestamp}:{token_id}"
        
        # Create secure hash
        token_hash = hashlib.sha256(token_data.encode()).hexdigest()
        
        # Store token metadata in cache
        token_key = f"{self.cache_prefix}{token_hash}"
        token_metadata = {
            'token_hash': token_hash,
            'media_friendly_token': media_friendly_token,
            'user_id': user_id,
            'permissions': permissions or ['view'],
            'created_at': datetime.utcnow().isoformat(),
            'expires_at': (datetime.utcnow() + timedelta(hours=self.token_expiry_hours)).isoformat(),
            'access_count': 0
        }
        
        # Store in cache with expiry
        cache.set(token_key, token_metadata, self.token_expiry_hours * 3600)
        
        return token_hash
    
    def validate_token(self, token_hash, media_friendly_token, required_permission='view'):
        """Validate an access token and check permissions"""
        token_key = f"{self.cache_prefix}{token_hash}"
        token_metadata = cache.get(token_key)
        
        if not token_metadata:
            return False, "Token not found or expired"
        
        # Check if token matches the media
        if token_metadata['media_friendly_token'] != media_friendly_token:
            return False, "Token does not match media"
        
        # Check expiration
        expires_at = datetime.fromisoformat(token_metadata['expires_at'])
        if datetime.utcnow() > expires_at:
            cache.delete(token_key)
            return False, "Token expired"
        
        # Check permissions
        if required_permission not in token_metadata['permissions']:
            return False, "Insufficient permissions"
        
        # Update access count
        token_metadata['access_count'] += 1
        cache.set(token_key, token_metadata, self.token_expiry_hours * 3600)
        
        return True, "Token valid"
    
    def revoke_token(self, token_hash):
        """Revoke a specific token"""
        token_key = f"{self.cache_prefix}{token_hash}"
        cache.delete(token_key)
        return True
    
    def revoke_all_tokens_for_media(self, media_friendly_token):
        """Revoke all tokens for a specific media item"""
        # This would require a more sophisticated cache structure in production
        # For now, we'll handle this at the application level
        pass
    
    def get_token_info(self, token_hash):
        """Get information about a token"""
        token_key = f"{self.cache_prefix}{token_hash}"
        return cache.get(token_key)


class PresignedURLManager:
    """Manager for generating presigned S3 URLs with token validation"""
    
    def __init__(self):
        self.token_manager = TokenManager()
    
    def generate_presigned_url(self, media_object, token_hash, operation='get_object'):
        """Generate a presigned URL for S3 object with token validation"""
        # Validate token first
        is_valid, message = self.token_manager.validate_token(
            token_hash, 
            media_object.friendly_token,
            'view'
        )
        
        if not is_valid:
            return None, message
        
        # Check if media is in Glacier and needs restoration
        if hasattr(media_object, 'storage_class') and media_object.storage_class in ['GLACIER', 'DEEP_ARCHIVE']:
            return None, "Media is archived in Glacier and needs restoration"
        
        # Generate presigned URL
        try:
            import boto3
            from botocore.exceptions import ClientError
            
            s3_client = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1')
            )
            
            url = s3_client.generate_presigned_url(
                operation,
                Params={
                    'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                    'Key': media_object.media_file.name
                },
                ExpiresIn=self.token_manager.token_expiry_hours * 3600
            )
            return url, "URL generated successfully"
            
        except ImportError:
            return None, "boto3 not available"
        except ClientError as e:
            return None, f"S3 error: {str(e)}"
        except Exception as e:
            return None, f"Error generating URL: {str(e)}"


class MediaAccessLog:
    """Log media access for security and analytics"""
    
    @staticmethod
    def log_access(media_object, user_id, token_hash, ip_address, user_agent):
        """Log media access attempt"""
        # In production, you'd store this in a database
        # For now, we'll just print for demonstration
        print(f"Media access: {media_object.friendly_token} by user {user_id} from {ip_address}")
        
        # You could store this in a database table like:
        # MediaAccessLog.objects.create(
        #     media=media_object,
        #     user_id=user_id,
        #     token_hash=token_hash,
        #     ip_address=ip_address,
        #     user_agent=user_agent,
        #     accessed_at=timezone.now()
        # )


# Django model for persistent token storage (optional)
class MediaAccessToken(models.Model):
    """Model for storing media access tokens (optional persistent storage)"""
    
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    media = models.ForeignKey('files.Media', on_delete=models.CASCADE, related_name='access_tokens')
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, null=True, blank=True)
    permissions = models.JSONField(default=list)  # ['view', 'download', 'edit']
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    max_uses = models.IntegerField(default=0)  # 0 = unlimited
    use_count = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'media_access_tokens'
        indexes = [
            models.Index(fields=['media', 'is_active']),
            models.Index(fields=['expires_at']),
        ]
    
    def is_valid(self):
        """Check if token is still valid"""
        if not self.is_active:
            return False
        if timezone.now() > self.expires_at:
            return False
        if self.max_uses > 0 and self.use_count >= self.max_uses:
            return False
        return True
    
    def increment_use_count(self):
        """Increment the use count"""
        self.use_count += 1
        self.save(update_fields=['use_count'])


# Utility functions for easy integration
def create_media_access_token(media_friendly_token, user_id=None, permissions=None, expiry_hours=24):
    """Convenience function to create a media access token"""
    token_manager = TokenManager()
    return token_manager.generate_secure_token(
        media_friendly_token, 
        user_id, 
        permissions
    )


def validate_media_access_token(token_hash, media_friendly_token, required_permission='view'):
    """Convenience function to validate a media access token"""
    token_manager = TokenManager()
    return token_manager.validate_token(token_hash, media_friendly_token, required_permission)


def generate_secure_media_url(media_object, token_hash):
    """Convenience function to generate a secure media URL"""
    url_manager = PresignedURLManager()
    return url_manager.generate_presigned_url(media_object, token_hash)