import datetime
from decimal import Decimal
from io import BytesIO
import os
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.placement.models import OJTPlacement
from apps.user_profile.models import Profile


def _make_image_bytes(fmt='PNG'):
    buf = BytesIO()
    img = Image.new('RGB', (16, 16), color=(193, 98, 45))
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf.read()


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='prof_user',
            email='prof@example.com',
            password='Password123!',
            first_name='Ana',
            last_name='Reyes',
        )
        self.client.force_login(self.user)

    def test_profile_shows_fields_account_created_and_active_placement(self):
        OJTPlacement.objects.create(
            user=self.user,
            company_name='Acme Tech',
            company_address='123 Rizal Ave',
            supervisor_name='Engr. Pedro',
            supervisor_email='pedro@acme.example',
            required_hours=Decimal('480.00'),
            start_date=datetime.date(2026, 9, 1),
            end_date=datetime.date(2026, 12, 31),
        )
        resp = self.client.get(reverse('profile:profile'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Account created')
        self.assertContains(resp, 'Acme Tech')
        self.assertContains(resp, reverse('placement:placement'))

        post_resp = self.client.post(
            reverse('profile:profile'),
            {
                'first_name': 'Ana',
                'last_name': 'Reyes',
                'email': 'prof@example.com',
                'student_id': '2023-9999',
                'course': 'BS IT',
                'school': 'Metro University',
                'bio': 'OJT intern',
            },
        )
        self.assertRedirects(post_resp, reverse('profile:profile'))
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(profile.student_id, '2023-9999')
        self.assertEqual(profile.course, 'BS IT')
        self.assertEqual(profile.school, 'Metro University')

    def test_photo_validation_and_old_file_deletion(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                # 1. Reject non-image / corrupt bytes
                bad_file = SimpleUploadedFile('evil.txt', b'not an image', content_type='text/plain')
                bad_resp = self.client.post(
                    reverse('profile:profile'),
                    {
                        'first_name': 'Ana',
                        'last_name': 'Reyes',
                        'email': 'prof@example.com',
                        'profile_image': bad_file,
                    },
                )
                self.assertEqual(bad_resp.status_code, 200)
                self.assertContains(bad_resp, 'Upload a valid image')

                # 1b. Reject valid GIF (only JPG/PNG/WebP allowed)
                gif_file = SimpleUploadedFile('anim.gif', _make_image_bytes('GIF'), content_type='image/gif')
                gif_resp = self.client.post(
                    reverse('profile:profile'),
                    {
                        'first_name': 'Ana',
                        'last_name': 'Reyes',
                        'email': 'prof@example.com',
                        'profile_image': gif_file,
                    },
                )
                self.assertEqual(gif_resp.status_code, 200)
                self.assertContains(gif_resp, 'Only JPG, PNG, and WebP images are permitted.')

                # 2. Reject oversized file (> 2MB)
                big_file = SimpleUploadedFile('big.png', _make_image_bytes('PNG') + b'\x00' * (2 * 1024 * 1024 + 10), content_type='image/png')
                big_resp = self.client.post(
                    reverse('profile:profile'),
                    {
                        'first_name': 'Ana',
                        'last_name': 'Reyes',
                        'email': 'prof@example.com',
                        'profile_image': big_file,
                    },
                )
                self.assertEqual(big_resp.status_code, 200)
                self.assertContains(big_resp, 'exceeds the 2 MB size limit')

                # 3. Valid PNG upload saves, and replacing deletes old file
                img1 = SimpleUploadedFile('first.png', _make_image_bytes('PNG'), content_type='image/png')
                self.client.post(
                    reverse('profile:profile'),
                    {
                        'first_name': 'Ana',
                        'last_name': 'Reyes',
                        'email': 'prof@example.com',
                        'profile_image': img1,
                    },
                )
                profile = Profile.objects.get(user=self.user)
                first_path = os.path.join(tmp_media, profile.profile_image.name)
                self.assertTrue(os.path.exists(first_path))

                img2 = SimpleUploadedFile('second.jpg', _make_image_bytes('JPEG'), content_type='image/jpeg')
                self.client.post(
                    reverse('profile:profile'),
                    {
                        'first_name': 'Ana',
                        'last_name': 'Reyes',
                        'email': 'prof@example.com',
                        'profile_image': img2,
                    },
                )
                profile.refresh_from_db()
                second_path = os.path.join(tmp_media, profile.profile_image.name)
                self.assertTrue(os.path.exists(second_path))
                self.assertFalse(os.path.exists(first_path))
