"""
Helper functions for file operations in MediaCMS
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

from django.conf import settings
from django.core.files.storage import default_storage
from django.utils.encoding import force_bytes

from .exceptions import FileTypeError

try:
    import filetype
except ImportError:
    filetype = None


def get_file_name(filename):
    """Get file name without extension"""
    return os.path.splitext(os.path.basename(filename))[0]


def get_file_extension(filename):
    """Get file extension"""
    return os.path.splitext(os.path.basename(filename))[1][1:].lower()


def get_file_type(file_path):
    """Get file type using filetype library or fallback to extension"""
    if filetype:
        try:
            kind = filetype.guess(file_path)
            if kind:
                return kind.extension
        except (OSError, IOError):
            pass

    # Fallback to extension-based detection
    extension = get_file_extension(file_path)
    if extension in ['mp4', 'avi', 'mov', 'wmv', 'flv', 'webm', 'mkv', 'm4v', '3gp']:
        return 'video'
    elif extension in ['jpg', 'jpeg', 'png', 'gif', 'bmp', 'webp']:
        return 'image'
    elif extension in ['mp3', 'wav', 'ogg', 'flac', 'aac', 'm4a']:
        return 'audio'
    elif extension == 'pdf':
        return 'pdf'
    return None


def url_from_path(path):
    """Generate URL from file path, handling both local and S3 storage"""
    if hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE:
        # For S3 storage, the path is already the key in the bucket
        # We need to construct the URL properly
        if hasattr(settings, 'MEDIA_URL') and settings.MEDIA_URL:
            # Remove the media root part from the path to get the relative path
            if hasattr(settings, 'MEDIA_ROOT') and settings.MEDIA_ROOT:
                relative_path = path.replace(settings.MEDIA_ROOT, '').lstrip('/')
            else:
                relative_path = path
            return settings.MEDIA_URL + relative_path
        else:
            # Fallback: use the default storage URL
            return default_storage.url(path)
    else:
        # Local storage
        if hasattr(settings, 'MEDIA_URL') and settings.MEDIA_URL:
            # Remove the media root part from the path to get the relative path
            relative_path = path.replace(settings.MEDIA_ROOT, '').lstrip('/')
            return settings.MEDIA_URL + relative_path
        else:
            return '/media/' + path.replace(settings.MEDIA_ROOT, '').lstrip('/')


def rm_file(file_path):
    """Remove file, handling both local and S3 storage"""
    try:
        if hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE:
            # For S3 storage, use the storage backend to delete
            if default_storage.exists(file_path):
                default_storage.delete(file_path)
        else:
            # Local storage
            if os.path.exists(file_path):
                os.remove(file_path)
    except (OSError, IOError):
        pass


def rm_dir(dir_path):
    """Remove directory, handling both local and S3 storage"""
    try:
        if hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE:
            # For S3, we need to list and delete all files in the "directory"
            # S3 doesn't have real directories, so we delete files with the prefix
            dir_prefix = dir_path.replace(settings.MEDIA_ROOT, '').lstrip('/')
            files = default_storage.listdir(dir_prefix)[1]
            for file in files:
                file_path = os.path.join(dir_prefix, file)
                default_storage.delete(file_path)
        else:
            # Local storage
            if os.path.exists(dir_path):
                shutil.rmtree(dir_path)
    except (OSError, IOError):
        pass


def create_temp_file(suffix="", prefix="tmp", dir=None):
    """Create a temporary file"""
    fd, filename = tempfile.mkstemp(suffix=suffix, prefix=prefix, dir=dir)
    os.close(fd)
    return filename


def run_command(command, shell=False):
    """Run a shell command"""
    try:
        process = subprocess.Popen(
            command,
            shell=shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stdout, stderr = process.communicate()
        return process.returncode, stdout, stderr
    except Exception as e:
        return -1, b"", force_bytes(str(e))


def media_file_info(file_path):
    """Get media file information using ffprobe"""
    if not os.path.exists(file_path) and not (hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE):
        return {"fail": True, "error": "File not found"}

    command = [
        settings.FFPROBE_COMMAND,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        file_path,
    ]

    returncode, stdout, stderr = run_command(command)

    if returncode != 0:
        return {"fail": True, "error": stderr.decode('utf-8', errors='ignore')}

    try:
        import json
        info = json.loads(stdout)
        
        # Calculate MD5 if enabled
        md5sum = None
        if settings.CALCULATE_MD5SUM:
            if hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE:
                # For S3 files, we'd need to download to calculate MD5
                # This might be expensive, so we might skip it for S3
                pass
            else:
                with open(file_path, 'rb') as f:
                    md5sum = hashlib.md5(f.read()).hexdigest()

        result = {
            "file_size": os.path.getsize(file_path) if not (hasattr(settings, 'USE_S3_STORAGE') and settings.USE_S3_STORAGE) else default_storage.size(file_path),
            "md5sum": md5sum,
        }

        # Extract video and audio information
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video":
                result["is_video"] = True
                result["video_duration"] = float(stream.get("duration", 0))
                result["video_height"] = int(stream.get("height", 0))
                result["video_info"] = stream
            elif stream.get("codec_type") == "audio":
                result["is_audio"] = True
                result["audio_info"] = stream

        result["format"] = info.get("format", {})
        return result

    except Exception as e:
        return {"fail": True, "error": str(e)}


def clean_query(text):
    """Clean search query text"""
    if not text:
        return ""
    # Remove special characters and extra whitespace
    text = re.sub(r'[^\w\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def show_file_size(size_bytes):
    """Convert bytes to human readable format"""
    if not size_bytes:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    return f"{size_bytes:.2f} {size_names[i]}"


def produce_friendly_token():
    """Generate a friendly token for media identification"""
    import random
    import string
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=settings.FRIENDLY_TOKEN_LEN))


def get_portal_workflow():
    """Get the portal workflow setting"""
    return getattr(settings, 'PORTAL_WORKFLOW', 'public')


def get_default_state(user=None):
    """Get default media state based on user and portal settings"""
    workflow = get_portal_workflow()
    
    if workflow == "public":
        return "public"
    elif workflow == "private":
        return "private"
    elif workflow == "unlisted":
        return "unlisted"
    
    # Default fallback
    return "public"
