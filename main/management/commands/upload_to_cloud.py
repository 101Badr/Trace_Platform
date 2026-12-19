"""Upload local files to Cloudflare R2 (django-storages).

  python manage.py upload_to_cloud --media    # private uploads: <app>/media/** → R2_MEDIA_BUCKET/<app>/**
  python manage.py upload_to_cloud --videos   # landing videos → R2_PUBLIC_BUCKET/videos/, prints the .env lines

Existing files in the bucket are skipped (--media), so it is safe to run again.
File names and keys are never printed; only counts and public video URLs.
"""

import re
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from main.storage import cloud_media_enabled, private_cloud_storage, public_cloud_storage

APPS = ("accounts", "reports", "matching")
VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}


class Command(BaseCommand):
    help = "يرفع الرفوعات الخاصة (--media) أو فيديوهات الصفحة الرئيسية (--videos) إلى Cloudflare R2."

    def add_arguments(self, parser):
        parser.add_argument("--media", action="store_true", help="رفع صور البلاغات والإثباتات والشعارات إلى الحاوية الخاصة.")
        parser.add_argument("--videos", action="store_true", help="رفع الفيديوهات إلى الحاوية العامة.")
        parser.add_argument("--videos-dir", default=str(Path(settings.BASE_DIR) / "main" / "static" / "main" / "videos"),
                            help="مجلد الفيديوهات (الافتراضي main/static/main/videos).")

    def handle(self, *args, **options):
        if not (options["media"] or options["videos"]):
            raise CommandError("حدد --media أو --videos (أو الاثنين).")
        if not all([settings.R2_ACCOUNT_ID, settings.R2_ACCESS_KEY_ID, settings.R2_SECRET_ACCESS_KEY]):
            raise CommandError("اضبط R2_ACCOUNT_ID و R2_ACCESS_KEY_ID و R2_SECRET_ACCESS_KEY في ملف .env أولاً.")
        if options["media"]:
            self._media()
        if options["videos"]:
            self._videos(Path(options["videos_dir"]))

    def _media(self):
        if not cloud_media_enabled():
            raise CommandError("اضبط R2_MEDIA_BUCKET في .env (حاوية خاصة) قبل رفع الرفوعات.")
        for app in APPS:
            root = Path(settings.APP_MEDIA_ROOTS[app])
            storage = private_cloud_storage(app)
            uploaded = skipped = 0
            for path in sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []:
                name = path.relative_to(root).as_posix()  # the same name the database stores
                if storage.exists(name):
                    skipped += 1
                    continue
                with path.open("rb") as fh:
                    saved = storage.save(name, File(fh))
                if saved != name:
                    raise CommandError(f"{app}: تغيّر اسم ملف أثناء الرفع، توقف الرفع.")
                uploaded += 1
            self.stdout.write(f"{app}: رُفع {uploaded}، موجود مسبقاً {skipped}")
        self.stdout.write(self.style.SUCCESS("تم. الموقع يقرأ الرفوعات الآن من R2 (الحاوية الخاصة)."))

    def _videos(self, folder: Path):
        if not (settings.R2_PUBLIC_BUCKET and settings.R2_PUBLIC_URL):
            raise CommandError("اضبط R2_PUBLIC_BUCKET و R2_PUBLIC_URL في .env قبل رفع الفيديوهات.")
        files = sorted(p for p in folder.glob("*") if p.suffix.lower() in VIDEO_TYPES) if folder.exists() else []
        if not files:
            raise CommandError(f"ما فيه فيديوهات في {folder}")
        storage = public_cloud_storage()
        lines = []
        for path in files:
            key = f"videos/{path.name}"
            storage.object_parameters = {"ContentType": VIDEO_TYPES[path.suffix.lower()],
                                         "CacheControl": "public, max-age=31536000"}
            with path.open("rb") as fh:
                storage.save(key, File(fh))
            url = f"{settings.R2_PUBLIC_URL}/{key}"
            match = re.fullmatch(r"trace-(\w+)", path.stem)
            lines.append(f"{match.group(1).upper()}_VIDEO_URL={url}" if match else f"# {url}")
            self.stdout.write(f"رُفع {path.name} ({path.stat().st_size // (1024 * 1024)} ميجا)")
        self.stdout.write(self.style.SUCCESS("انسخ هذي الأسطر إلى ملف .env:"))
        for line in lines:
            self.stdout.write(line)
