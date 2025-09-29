# Amazon S3 Storage Setup for MediaCMS

This guide explains how to configure MediaCMS to use Amazon S3 for media storage, including Glacier archiving and token protection features.

## Prerequisites

- AWS account with S3 access
- S3 bucket created
- AWS credentials (Access Key ID and Secret Access Key)

## Environment Variables

Add the following environment variables to enable S3 storage:

```bash
# Required AWS Credentials
AWS_ACCESS_KEY_ID=your_access_key_id
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_STORAGE_BUCKET_NAME=your-bucket-name

# Optional AWS Configuration
AWS_S3_REGION_NAME=us-east-1  # Default: us-east-1
AWS_S3_CUSTOM_DOMAIN=cdn.yourdomain.com  # Optional: Custom CDN domain
AWS_S3_MEDIA_LOCATION=media  # Default: media

# Glacier Archive Configuration (Optional)
GLACIER_TRANSITION_DAYS=365  # Days before moving to Glacier (default: 365)
GLACIER_RESTORE_EXPIRY_DAYS=7  # Days restored files remain available (default: 7)

# Token Protection Configuration (Optional)
TOKEN_EXPIRY_HOURS=24  # Hours until tokens expire (default: 24)
```

## File Structure on S3

When using S3 storage, files will be organized in the following structure:

```
bucket-name/
├── static/                 # Static files (CSS, JS, images)
└── media/                 # Media files
    ├── original/          # Original uploaded media files
    │   └── user/
    │       └── {username}/
    ├── encoded/           # Encoded media files
    │   └── {profile_id}/
    │       └── {username}/
    ├── thumbnails/        # Thumbnails and posters
    │   └── user/
    │       └── {username}/
    ├── subtitles/         # Subtitle files
    │   └── user/
    │       └── {username}/
    └── hls/               # HLS streaming files
```

## S3 Bucket Policy

Your S3 bucket should have a policy that allows public read access for media files. Here's an example policy:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "PublicReadGetObject",
            "Effect": "Allow",
            "Principal": "*",
            "Action": "s3:GetObject",
            "Resource": "arn:aws:s3:::your-bucket-name/media/*"
        }
    ]
}
```

**Note:** Make sure to replace `your-bucket-name` with your actual bucket name.

## CORS Configuration

If you're serving media files to web applications, configure CORS on your S3 bucket:

```json
[
    {
        "AllowedHeaders": ["*"],
        "AllowedMethods": ["GET", "HEAD"],
        "AllowedOrigins": ["*"],
        "ExposeHeaders": ["ETag"]
    }
]
```

## Migration from Local Storage

If you're migrating from local file storage to S3:

1. **Backup your data**: Ensure you have backups of your media files
2. **Sync files to S3**: Use AWS CLI to sync your existing media files:
   ```bash
   aws s3 sync /path/to/your/media_files/ s3://your-bucket-name/media/ --acl public-read
   ```
3. **Update environment variables**: Add the S3 configuration environment variables
4. **Restart application**: Restart your MediaCMS instance

## Configuration Examples

### Docker Compose

Add environment variables to your `docker-compose.yml`:

```yaml
environment:
  - AWS_ACCESS_KEY_ID=your_access_key_id
  - AWS_SECRET_ACCESS_KEY=your_secret_access_key
  - AWS_STORAGE_BUCKET_NAME=your-bucket-name
  - AWS_S3_REGION_NAME=us-east-1
```

### Local Development

Create a `.env` file in your project root:

```bash
AWS_ACCESS_KEY_ID=your_access_key_id
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_STORAGE_BUCKET_NAME=your-bucket-name
AWS_S3_REGION_NAME=us-east-1
```

## Benefits of S3 Storage

- **Scalability**: Automatically scales with your storage needs
- **Durability**: 99.999999999% durability for stored objects
- **Availability**: 99.99% availability SLA
- **Cost-effective**: Pay only for what you use
- **CDN Integration**: Easy integration with CloudFront for global delivery
- **Security**: Fine-grained access control and encryption options

## Troubleshooting

### Common Issues

1. **Permission denied errors**: Check AWS credentials and bucket policies
2. **File upload failures**: Verify bucket exists and has proper permissions
3. **URL generation issues**: Check `AWS_S3_CUSTOM_DOMAIN` configuration

### Debug Mode

Enable debug logging by setting:

```python
# In local_settings.py
import logging
logging.getLogger('boto3').setLevel(logging.DEBUG)
logging.getLogger('botocore').setLevel(logging.DEBUG)
```

## Security Considerations

1. **IAM Roles**: Use IAM roles instead of access keys when possible (especially in production)
2. **Bucket Policies**: Restrict bucket access to specific IP ranges if needed
3. **Encryption**: Enable server-side encryption for sensitive content
4. **Lifecycle Policies**: Configure lifecycle rules to manage storage costs

## Advanced Features

### S3 Glacier Archive Support

MediaCMS can automatically move old media files to Amazon S3 Glacier for cost-effective long-term storage:

```python
from cms.glacier_management import GlacierManager

# Archive media older than configured days
manager = GlacierManager()
media_queryset = Media.objects.filter(add_date__lt=timezone.now() - timedelta(days=365))
archived, failed = manager.archive_old_media(media_queryset)

# Create automatic lifecycle policy
manager.create_lifecycle_policy()
```

**Configuration Options:**
- `GLACIER_TRANSITION_DAYS`: Days before moving files to Glacier (default: 365)
- `GLACIER_RESTORE_EXPIRY_DAYS`: Days restored files remain available (default: 7)

### Token Protection for Secure Access

Protect your media files with secure token-based access:

```python
from files.token_protection import create_media_access_token, validate_media_access_token, generate_secure_media_url

# Create access token
token = create_media_access_token(
    media_friendly_token="abc123def",
    user_id=1,
    permissions=['view', 'download'],
    expiry_hours=24
)

# Validate token
is_valid, message = validate_media_access_token(token, "abc123def", 'view')

# Generate secure URL
secure_url, message = generate_secure_media_url(media_object, token)
```

**Configuration Options:**
- `TOKEN_EXPIRY_HOURS`: Hours until tokens expire (default: 24)

**Features:**
- Time-limited access tokens
- Permission-based access control
- Secure presigned S3 URLs
- Access logging and monitoring

## Cost Optimization

1. **Storage Classes**: Use S3 Intelligent-Tiering for automatic cost savings
2. **Lifecycle Rules**: Move older files to cheaper storage classes including Glacier
3. **CDN**: Use CloudFront to reduce data transfer costs
4. **Monitoring**: Set up billing alerts to monitor costs
5. **Glacier Archiving**: Archive old media to Glacier for significant cost savings