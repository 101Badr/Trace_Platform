"""main: public pages, the interactive hero, landing films, shared template filters and the
app-based layout (each app owns its templates, static files and private uploads)."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Organization, UserProfile


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for name in ("main:landing", "main:privacy", "main:terms", "main:ui_showcase"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_landing_engine_demo_uses_real_engine(self):
        response = self.client.get(reverse("main:landing"))
        demo = response.context["demo"]
        self.assertGreaterEqual(demo["result"].score, 45)

    def test_custom_404(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "404", status_code=404)


class TemplateFilterTests(TestCase):
    def test_ring_offset_is_not_localized(self):
        from django.template import Context, Template
        from django.utils import translation
        with translation.override("ar"):
            html = Template("{{ 92.6|ring_offset }}").render(Context())
        self.assertNotIn(",", html)
        self.assertEqual(html, "20.46")


class LandingVideoTests(TestCase):
    def test_storyboard_without_videos(self):
        from django.test import override_settings
        with override_settings(EXPLAINER_VIDEO_URL="", INTRO_VIDEO_URL="", JOURNEY_VIDEO_URL=""):
            response = self.client.get(reverse("main:landing"))
        self.assertNotContains(response, "data-video-tabs")

    def test_both_videos_render_switcher(self):
        from django.test import override_settings
        with override_settings(EXPLAINER_VIDEO_URL="/static/main/videos/trace-explainer.mp4",
                               INTRO_VIDEO_URL="/static/main/videos/trace-intro.mp4"):
            response = self.client.get(reverse("main:landing"))
        self.assertContains(response, "data-video-tabs")
        self.assertContains(response, "trace-intro.mp4")
        self.assertContains(response, "trace-explainer.mp4")

    def test_journey_video_adds_third_tab(self):
        from django.test import override_settings
        with override_settings(EXPLAINER_VIDEO_URL="/static/main/videos/trace-explainer.mp4",
                               INTRO_VIDEO_URL="/static/main/videos/trace-intro.mp4",
                               JOURNEY_VIDEO_URL="/static/main/videos/trace-journey.mp4"):
            response = self.client.get(reverse("main:landing"))
        self.assertContains(response, 'data-video="journey"')
        self.assertContains(response, "trace-journey.mp4")
        self.assertContains(response, "data-video-panel", count=3)

    def test_single_video_has_no_switcher(self):
        from django.test import override_settings
        with override_settings(EXPLAINER_VIDEO_URL="/static/main/videos/trace-explainer.mp4", INTRO_VIDEO_URL="",
                               JOURNEY_VIDEO_URL=""):
            response = self.client.get(reverse("main:landing"))
        self.assertNotContains(response, "data-video-tabs")
        self.assertContains(response, "trace-explainer.mp4")


class LandingHeroScannerTests(TestCase):
    """The interactive hero is a static, honest demo: scene + scripts, no fake claims, video button only with a video."""

    def test_hero_scene_and_assets(self):
        response = self.client.get(reverse("main:landing"))
        self.assertContains(response, "data-scanner")
        self.assertContains(response, "trace-main-scene.webp")
        self.assertContains(response, "main/js/hero-scanner.js")
        self.assertContains(response, "main/css/hero-scanner.css")
        self.assertContains(response, "الأشياء تُفقد.")
        # The demo says plainly that it is illustrative and that the engine does not read images.
        self.assertContains(response, "عرض توضيحي")
        self.assertContains(response, "ولا يتعرّف على الأغراض من الصور")

    def test_video_button_only_when_a_video_exists(self):
        from django.test import override_settings
        with override_settings(EXPLAINER_VIDEO_URL="", INTRO_VIDEO_URL="", JOURNEY_VIDEO_URL=""):
            response = self.client.get(reverse("main:landing"))
        self.assertNotContains(response, "شاهد الفيديو التعريفي")
        with override_settings(EXPLAINER_VIDEO_URL="/static/main/videos/trace-explainer.mp4"):
            response = self.client.get(reverse("main:landing"))
        self.assertContains(response, "شاهد الفيديو التعريفي")


class AppBasedStructureTests(TestCase):
    """Each app owns its templates, static files and private uploads (see README → «هيكل المشروع»)."""

    def test_templates_come_from_their_app(self):
        from pathlib import Path

        from django.template.loader import get_template

        for name, app in [("main/base.html", "main"), ("main/public_base.html", "main"), ("main/landing.html", "main"),
                          ("main/includes/navbar.html", "main"), ("main/includes/sidebar.html", "main"),
                          ("main/components/field.html", "main"), ("main/errors/404.html", "main"),
                          ("accounts/login.html", "accounts"), ("accounts/dashboard_member.html", "accounts"),
                          ("accounts/includes/welcome_art.html", "accounts"),
                          ("reports/report_list.html", "reports"), ("reports/components/report_card.html", "reports"),
                          ("matching/match_compare.html", "matching"), ("matching/components/match_card.html", "matching")]:
            origin = Path(get_template(name).origin.name)
            self.assertEqual(origin.parts[-len(Path(name).parts) - 2], app, name)

    def test_static_files_are_namespaced_per_app(self):
        from django.contrib.staticfiles import finders

        for name in ["main/css/tokens.css", "main/css/themes.css", "main/js/hero-scanner.js",
                     "main/images/branding/favicon.svg", "main/images/hero/trace-main-scene.webp",
                     "main/images/items/keys.webp", "accounts/css/accounts.css", "reports/css/reports.css",
                     "matching/css/matching.css"]:
            self.assertTrue(finders.find(name), name)
        for old in ["css/tokens.css", "accounts/css/tokens.css", "accounts/js/main.js", "reports/images/items/keys.webp"]:
            self.assertIsNone(finders.find(old), old)

    def test_settings_package_is_traceplatform_and_not_an_app(self):
        from django.apps import apps
        from django.conf import settings

        self.assertEqual(settings.ROOT_URLCONF, "traceplatform.urls")
        self.assertEqual(settings.WSGI_APPLICATION, "traceplatform.wsgi.application")
        self.assertEqual([c.name for c in apps.get_app_configs() if c.name in {"main", "accounts", "reports", "matching",
                                                                                "traceplatform", "config"}],
                         ["main", "accounts", "reports", "matching"])

    def test_public_and_error_views_live_in_main(self):
        from django.urls import resolve

        from traceplatform import urls

        for path in ("/", "/privacy/", "/terms/", "/ui/"):
            self.assertEqual(resolve(path).func.__module__, "main.views", path)
        self.assertEqual(urls.handler404, "main.views.error_404")

    def test_uploads_use_each_apps_private_storage(self):
        from django.conf import settings

        from matching.models import Claim
        from reports.models import ReportImage

        fields = {"accounts": Organization._meta.get_field("logo"), "reports": ReportImage._meta.get_field("image"),
                  "matching": Claim._meta.get_field("proof_file")}
        for app, field in fields.items():
            self.assertEqual(field.storage.location, str(settings.APP_MEDIA_ROOTS[app].resolve()))
        self.assertEqual(UserProfile._meta.get_field("avatar").storage.app_label, "accounts")

    def test_media_folder_is_not_served(self):
        self.assertEqual(self.client.get("/media/private/reports/1/1/x.webp").status_code, 404)


class CloudStorageTests(TestCase):
    """django-storages + Cloudflare R2: off by default and in tests; private, signed and per-app when configured."""

    R2 = dict(CLOUD_MEDIA=True, R2_ACCOUNT_ID="acc123", R2_ACCESS_KEY_ID="test-key", R2_SECRET_ACCESS_KEY="test-secret",
              R2_MEDIA_BUCKET="trace-media", R2_PUBLIC_BUCKET="trace-public", R2_PUBLIC_URL="https://pub-x.r2.dev")

    def test_local_disk_by_default_and_always_in_tests(self):
        from django.conf import settings

        from main.storage import AppMediaStorage, app_storage

        self.assertFalse(settings.CLOUD_MEDIA)
        storage = app_storage("reports")
        self.assertIsInstance(storage, AppMediaStorage)
        self.assertEqual(storage.location, str(settings.APP_MEDIA_ROOTS["reports"].resolve()))

    def test_private_r2_storage_per_app(self):
        from django.test import override_settings
        from storages.backends.s3 import S3Storage

        from main.storage import app_storage

        with override_settings(**self.R2):
            storage = app_storage("reports")
            self.assertIsInstance(storage, S3Storage)
            self.assertEqual(storage.bucket_name, "trace-media")
            self.assertEqual(storage.location, "reports")
            self.assertEqual(storage.endpoint_url, "https://acc123.r2.cloudflarestorage.com")
            self.assertIsNone(storage.default_acl)
            self.assertFalse(storage.file_overwrite)
            # Any generated URL is signed and short-lived (built locally, no network call).
            url = storage.url("1/2/photo.webp")
            self.assertIn("X-Amz-Signature=", url)
            self.assertIn("X-Amz-Expires=300", url)
            self.assertIn("/reports/1/2/photo.webp", url)
            self.assertEqual(app_storage("matching").location, "matching")

    def test_public_storage_is_only_for_videos_and_unsigned(self):
        from django.test import override_settings

        from main.storage import public_cloud_storage

        with override_settings(**self.R2):
            storage = public_cloud_storage()
            self.assertEqual(storage.bucket_name, "trace-public")
            self.assertFalse(storage.querystring_auth)

    def test_upload_command_needs_a_target_and_keys(self):
        from django.core.management import CommandError, call_command
        from django.test import override_settings

        with self.assertRaises(CommandError):
            call_command("upload_to_cloud")
        with override_settings(R2_ACCOUNT_ID="", R2_ACCESS_KEY_ID="", R2_SECRET_ACCESS_KEY=""):
            with self.assertRaises(CommandError):
                call_command("upload_to_cloud", "--media")
        with override_settings(**dict(self.R2, R2_PUBLIC_BUCKET="", R2_PUBLIC_URL="")):
            with self.assertRaises(CommandError):
                call_command("upload_to_cloud", "--videos")
