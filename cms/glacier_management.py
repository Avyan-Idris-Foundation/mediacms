"""
Amazon S3 Glacier archive management for MediaCMS
"""
import os
import boto3
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from botocore.exceptions import ClientError


class GlacierManager:
    """Manager for S3 Glacier archive operations"""
    
    def __init__(self):
        if not self.is_s3_enabled():
            raise Exception("S3 storage is not enabled")
        
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1')
        )
        
        self.glacier_transition_days = getattr(settings, 'GLACIER_TRANSITION_DAYS', 365)
        self.restore_expiry_days = getattr(settings, 'GLACIER_RESTORE_EXPIRY_DAYS', 7)
    
    def is_s3_enabled(self):
        """Check if S3 storage is enabled"""
        return all([
            getattr(settings, 'AWS_ACCESS_KEY_ID', None),
            getattr(settings, 'AWS_SECRET_ACCESS_KEY', None),
            getattr(settings, 'AWS_STORAGE_BUCKET_NAME', None)
        ])
    
    def get_media_age_days(self, media_object):
        """Calculate age of media in days"""
        if not media_object.add_date:
            return 0
        return (timezone.now() - media_object.add_date).days
    
    def should_archive_to_glacier(self, media_object):
        """Check if media should be archived to Glacier"""
        age_days = self.get_media_age_days(media_object)
        return age_days >= self.glacier_transition_days
    
    def get_object_storage_class(self, key):
        """Get the current storage class of an S3 object"""
        try:
            response = self.s3_client.head_object(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                Key=key
            )
            return response.get('StorageClass', 'STANDARD')
        except ClientError as e:
            print(f"Error getting storage class for {key}: {e}")
            return None
    
    def transition_to_glacier(self, key):
        """Transition an S3 object to Glacier storage class"""
        try:
            # Copy the object to itself with Glacier storage class
            self.s3_client.copy_object(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                CopySource={'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': key},
                Key=key,
                StorageClass='GLACIER',
                MetadataDirective='COPY'
            )
            return True
        except ClientError as e:
            print(f"Error transitioning {key} to Glacier: {e}")
            return False
    
    def restore_from_glacier(self, key):
        """Restore an object from Glacier"""
        try:
            # Initiate restore request
            self.s3_client.restore_object(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                Key=key,
                RestoreRequest={
                    'Days': self.restore_expiry_days,
                    'GlacierJobParameters': {
                        'Tier': 'Expedited'  # Can be 'Expedited', 'Standard', or 'Bulk'
                    }
                }
            )
            return True
        except ClientError as e:
            print(f"Error restoring {key} from Glacier: {e}")
            return False
    
    def is_object_restored(self, key):
        """Check if a Glacier object is currently restored"""
        try:
            response = self.s3_client.head_object(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                Key=key
            )
            
            # Check if object is in restored state
            if 'Restore' in response:
                restore_status = response['Restore']
                if 'ongoing-request="false"' in restore_status:
                    return True
            return False
        except ClientError as e:
            print(f"Error checking restore status for {key}: {e}")
            return False
    
    def archive_old_media(self, media_queryset):
        """Archive old media files to Glacier"""
        archived_count = 0
        failed_count = 0
        
        for media in media_queryset:
            if self.should_archive_to_glacier(media):
                # Get the S3 key for the media file
                media_key = media.media_file.name
                
                # Check current storage class
                current_class = self.get_object_storage_class(media_key)
                if current_class in ['GLACIER', 'DEEP_ARCHIVE']:
                    continue  # Already archived
                
                # Transition to Glacier
                if self.transition_to_glacier(media_key):
                    archived_count += 1
                    print(f"Archived to Glacier: {media_key}")
                else:
                    failed_count += 1
        
        return archived_count, failed_count
    
    def create_lifecycle_policy(self):
        """Create S3 lifecycle policy for automatic Glacier transitions"""
        lifecycle_config = {
            'Rules': [
                {
                    'ID': 'ArchiveToGlacier',
                    'Filter': {
                        'Prefix': 'media/original/'  # Only archive original media files
                    },
                    'Status': 'Enabled',
                    'Transitions': [
                        {
                            'Days': self.glacier_transition_days,
                            'StorageClass': 'GLACIER'
                        }
                    ]
                }
            ]
        }
        
        try:
            self.s3_client.put_bucket_lifecycle_configuration(
                Bucket=settings.AWS_STORAGE_BUCKET_NAME,
                LifecycleConfiguration=lifecycle_config
            )
            return True
        except ClientError as e:
            print(f"Error creating lifecycle policy: {e}")
            return False


# Helper functions for token protection
class TokenManager:
    """Manager for secure token-based access to archived media"""
    
    def __init__(self):
        self.token_expiry_hours = getattr(settings, 'TOKEN_EXPIRY_HOURS', 24)
    
    def generate_access_token(self, media_friendly_token, user_id=None):
        """Generate a secure access token for media"""
        import hashlib
        import secrets
        from datetime import datetime, timedelta
        
        # Create a unique token
        token_data = f"{media_friendly_token}:{user_id or 'anonymous'}:{datetime.utcnow().isoformat()}"
        token = hashlib.sha256(token_data.encode()).hexdigest()
        
        # Store token with expiry
        expiry = datetime.utcnow() + timedelta(hours=self.token_expiry_hours)
        
        # In a real implementation, you'd store this in a database or cache
        # For now, we'll return the token and the caller should handle storage
        return {
            'token': token,
            'expiry': expiry,
            'media_friendly_token': media_friendly_token,
            'user_id': user_id
        }
    
    def validate_token(self, token, media_friendly_token):
        """Validate an access token"""
        # In a real implementation, you'd check against stored tokens
        # For now, this is a placeholder
        from datetime import datetime
        
        # Check if token exists and is not expired
        # This would typically involve database/cache lookup
        return True
    
    def generate_presigned_url(self, media_object, token):
        """Generate a presigned URL for S3 object with token validation"""
        if not self.validate_token(token, media_object.friendly_token):
            return None
        
        # Generate presigned URL that expires with the token
        s3_client = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1')
        )
        
        try:
            url = s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                    'Key': media_object.media_file.name
                },
                ExpiresIn=self.token_expiry_hours * 3600
            )
            return url
        except ClientError as e:
            print(f"Error generating presigned URL: {e}")
            return None