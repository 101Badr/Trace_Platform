from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.models import Invitation, Membership, Organization, UserProfile
from accounts.roles import ROLE_GROUP_NAMES
from accounts.testing import PASSWORD, add_member, make_org, make_report, make_user
from reports.models import Category, Location


class RoleGroupTests(TestCase):
    def test_role_groups_exist_with_permissions(self):
        for name in ROLE_GROUP_NAMES.values():
            group = Group.objects.get(name=name)
            self.assertTrue(group.permissions.exists(), name)

    def test_membership_syncs_groups_and_has_perm(self):
        org = make_org()
        member = make_user(org=org, role=Membership.Role.MEMBER)
        reviewer = make_user(org=org, role=Membership.Role.REVIEWER)
        self.assertTrue(member.has_perm("reports.add_report"))
        self.assertFalse(member.has_perm("matching.change_claim"))
        self.assertTrue(reviewer.has_perm("matching.change_claim"))
        self.assertTrue(reviewer.has_perm("reports.view_private_details"))
        self.assertFalse(member.has_perm("reports.view_private_details"))

    def test_removing_membership_removes_group(self):
        org = make_org()
        user = make_user(org=org, role=Membership.Role.STAFF)
        Membership.objects.get(user=user).delete()
        user = type(user).objects.get(pk=user.pk)
        self.assertFalse(user.groups.exists())
        self.assertFalse(user.has_perm("reports.view_inventory"))


class AuthFlowTests(TestCase):
    def test_register_creates_profile_and_redirects_to_onboarding(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "newuser", "first_name": "سعد", "last_name": "العلي", "email": "new@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertRedirects(response, reverse("accounts:onboarding"), fetch_redirect_response=False)
        user = type(self).user_model().objects.get(username="newuser")
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    @staticmethod
    def user_model():
        from django.contrib.auth import get_user_model
        return get_user_model()

    def test_login_with_email(self):
        make_user("loginuser")
        response = self.client.post(reverse("accounts:login"), {"username": "loginuser@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        user = make_user()
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertEqual(self.client.post(reverse("accounts:logout")).status_code, 302)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_user_without_org_goes_to_onboarding(self):
        self.client.force_login(make_user())
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertRedirects(response, reverse("accounts:onboarding"), fetch_redirect_response=False)


class OrganizationTests(TestCase):
    def test_create_organization_makes_creator_admin_with_defaults(self):
        user = make_user()
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:organization_create"), {
            "name": "جامعة الاختبار", "organization_type": "UNIVERSITY", "email": "", "phone": "", "address": "",
            "categories": ["حقائب", "هواتف"], "locations_text": "المكتبة\nمكتب المفقودات",
        })
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)
        org = Organization.objects.get(name="جامعة الاختبار")
        self.assertEqual(Membership.objects.get(user=user, organization=org).role, Membership.Role.ADMIN)
        self.assertEqual(Category.objects.filter(organization=org).count(), 2)
        self.assertTrue(Location.objects.get(organization=org, name="مكتب المفقودات").is_storage)
        self.assertEqual(UserProfile.objects.get(user=user).active_organization, org)

    def test_join_with_code_only_grants_member_role(self):
        org = make_org(allow_member_join=True)
        user = make_user()
        self.client.force_login(user)
        self.client.post(reverse("accounts:join_organization"), {"join_code": org.join_code})
        self.assertEqual(Membership.objects.get(user=user, organization=org).role, Membership.Role.MEMBER)

    def test_cannot_switch_to_foreign_organization(self):
        mine, foreign = make_org(), make_org()
        user = make_user(org=mine)
        self.client.force_login(user)
        self.client.post(reverse("accounts:switch_organization"), {"organization": foreign.pk})
        self.assertEqual(UserProfile.objects.get(user=user).active_organization, mine)

    def test_invitation_accept_assigns_role(self):
        org = make_org()
        admin = make_user(org=org, role=Membership.Role.ADMIN)
        invitation = Invitation.objects.create(organization=org, email="invited@example.com",
                                               role=Membership.Role.STAFF, created_by=admin)
        # Somebody else holding the link cannot use an invitation addressed to another email.
        self.client.force_login(make_user("someone"))
        self.assertEqual(self.client.post(invitation.get_absolute_url()).status_code, 403)
        invited = make_user("invited")
        self.client.force_login(invited)
        self.client.post(invitation.get_absolute_url())
        self.assertEqual(Membership.objects.get(user=invited, organization=org).role, Membership.Role.STAFF)


class AdminAreaPermissionTests(TestCase):
    def setUp(self):
        self.org = make_org()
        self.admin = make_user(org=self.org, role=Membership.Role.ADMIN)
        self.member = make_user(org=self.org, role=Membership.Role.MEMBER)

    def test_member_cannot_open_member_management_or_settings(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("accounts:members")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:organization_settings")).status_code, 403)

    def test_admin_can_manage_members(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:members")).status_code, 200)
        membership = Membership.objects.get(user=self.member)
        self.client.post(reverse("accounts:member_update", args=[membership.pk]), {"role": "STAFF", "is_active": "on"})
        membership.refresh_from_db()
        self.assertEqual(membership.role, Membership.Role.STAFF)

    def test_staff_cannot_see_the_member_directory(self):
        staff = make_user(org=self.org, role=Membership.Role.STAFF)
        self.assertFalse(Group.objects.get(name=ROLE_GROUP_NAMES[Membership.Role.STAFF])
                         .permissions.filter(codename="view_membership").exists())
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("accounts:members")).status_code, 403)
        dashboard = self.client.get(reverse("accounts:dashboard"))
        self.assertFalse(dashboard.context["nav"]["members"])
        self.assertNotContains(dashboard, reverse("accounts:members"))

    def test_staff_with_the_permission_alone_still_cannot_see_the_directory(self):
        from django.contrib.auth.models import Permission

        staff = make_user(org=self.org, role=Membership.Role.STAFF)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label="accounts", codename="view_membership"))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("accounts:members")).status_code, 403)

    def test_reviewer_sees_the_directory_read_only(self):
        reviewer = make_user(org=self.org, role=Membership.Role.REVIEWER)
        self.client.force_login(reviewer)
        response = self.client.get(reverse("accounts:members"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_manage"])
        self.assertNotContains(response, "invite-modal")
        self.assertTrue(self.client.get(reverse("accounts:dashboard")).context["nav"]["members"])
        membership = Membership.objects.get(user=self.member)
        self.assertEqual(self.client.post(reverse("accounts:member_update", args=[membership.pk]),
                                          {"role": "ADMIN"}).status_code, 403)

    def test_admin_cannot_manage_other_org_members(self):
        other = make_org()
        outsider = make_user(org=other)
        self.client.force_login(self.admin)
        membership = Membership.objects.get(user=outsider)
        response = self.client.post(reverse("accounts:member_update", args=[membership.pk]), {"role": "ADMIN"})
        self.assertEqual(response.status_code, 404)

    def test_dashboard_variants(self):
        make_report(self.org, self.member)
        self.client.force_login(self.member)
        self.assertTemplateUsed(self.client.get(reverse("accounts:dashboard")), "accounts/dashboard_member.html")
        self.client.force_login(self.admin)
        self.assertTemplateUsed(self.client.get(reverse("accounts:dashboard")), "accounts/dashboard_team.html")


class AccountPagesTests(TestCase):
    def test_auth_pages_render(self):
        for name in ("accounts:login", "accounts:register"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_switch_membership_inactive_org_is_ignored(self):
        org = make_org()
        user = make_user()
        add_member(user, org).delete()
        self.client.force_login(user)
        self.assertRedirects(self.client.get(reverse("accounts:dashboard")), reverse("accounts:onboarding"),
                             fetch_redirect_response=False)


class NoOrganizationLogoutTests(TestCase):
    """A new account that has not joined or created an organization can still log out."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user("fresh_user", password="x-test-pass-1")
        self.client.force_login(self.user)

    def test_onboarding_and_landing_offer_logout(self):
        logout_url = reverse("accounts:logout")
        for name in ("accounts:onboarding", "main:landing", "accounts:join_organization"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, name)
            self.assertContains(response, f'action="{logout_url}"', msg_prefix=name)
            self.assertContains(response, "إكمال الإعداد", msg_prefix=name)

    def test_logout_works_without_organization(self):
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("main:landing"))
        self.assertNotIn("_auth_user_id", self.client.session)
