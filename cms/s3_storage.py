"""
Amazon S3 storage configuration for MediaCMS
"""
import os
from django.conf import settings
from storages.backends.s3boto3 import S3Boto3Storage


class StaticS3Storage(S3Boto3Storage):
    """S3 storage for static files"""
    location = 'static'
    default_acl = 'public-read'


class MediaS3Storage(S3Boto3Storage):
    """S3 storage for media files"""
    
    def __init__(self, *args, **kwargs):
        # Use environment variable or default to 'media'
        self.location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media')
        self.default_acl = 'public-read'
        self.file_overwrite = False
        
        # Set custom domain if provided
        custom_domain = os.environ.get('AWS_S3_CUSTOM_DOMAIN')
        if custom_domain:
            self.custom_domain = custom_domain
            
        super().__init__(*args, **kwargs)


class OriginalMediaS3Storage(MediaS3Storage):
    """S3 storage for original media files"""
    location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media') + '/original'


class EncodedMediaS3Storage(MediaS3Storage):
    """S3 storage for encoded media files"""
    location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media') + '/encoded'


class ThumbnailS3Storage(MediaS3Storage):
    """S3 storage for thumbnails"""
    location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media') + '/thumbnails'


class SubtitlesS3Storage(MediaS3Storage):
    """S3 storage for subtitles"""
    location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media') + '/subtitles'


class HlsS3Storage(MediaS3Storage):
    """S3 storage for HLS files"""
    location = os.environ.get('AWS_S3_MEDIA_LOCATION', 'media') + '/hls'


# Helper function to determine if S3 storage should be used
def use_s3_storage():
    """Check if S3 storage should be used based on environment variables"""
    return all([
        os.environ.get('AWS_ACCESS_KEY_ID'),
        os.environ.get('AWS_SECRET_ACCESS_KEY'),
        os.environ.get('AWS_STORAGE_BUCKET_NAME')
    ])


# Get the appropriate storage backend based on configuration
def get_storage_backend(storage_type='default'):
    """Get the appropriate storage backend"""
    if not use_s3_storage():
        return None
    
    storage_map = {
        'default': MediaS3Storage,
        'static': StaticS3Storage,
        'original_media': OriginalMediaS3Storage,
        'encoded_media': EncodedMediaS3Storage,
        'thumbnails': ThumbnailS3Storage,
        'subtitles': SubtitlesS3Storage,
        'hls': HlsS3Storage,
    }
    
    return storage_map.get(storage_type, MediaS3Storage)