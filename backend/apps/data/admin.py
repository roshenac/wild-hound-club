"""Django Admin for Wild Hound Club staff (sign-in uses the Authentik-backed app session).

Safe by default: nothing can be hard-deleted here, money records are read-only, and anything with side effects in the
app (refunds, approvals, notifications, Stripe) either runs through the app's own rules (the actions below call the
same functions as the API) or stays in the React admin. Composite-key link tables (pack members, product sizes) are
shown on their parent page."""
from django import forms
from django.contrib import admin, messages
from django.db.models import Count, IntegerField, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.html import format_html_join

from apps.core.access import change_role
from apps.core.api import ApiError
from apps.core.notify import notify
from apps.data.models import (Achievement, Adventure, AdventureReview, Dog, Event, EventBooking, Pack, PackMember,
                              PaymentTransaction, Pod, PodMember, ShopOrder, ShopProduct, ShopProductSize, Skill, User,
                              WaitlistEntry)

# Staff access is granted by apps/core/admin_auth.py from the member role.
from django.contrib.auth.models import Group, User as DjangoUser  # noqa: E402

for _m in (Group, DjangoUser):
    if admin.site.is_registered(_m):
        admin.site.unregister(_m)

admin.site.site_header = "Wild Hound Club admin"
admin.site.site_title = "Wild Hound Club admin"
admin.site.index_title = "Club data"
admin.site.site_url = "/admin"  # "View site" opens the React admin


def count_of(model, fk: str, **filters):
    """Annotation: how many `model` rows point at this row (link tables use related_name='+', so no reverse joins)."""
    q = model.objects.filter(**{fk: OuterRef("pk")}, **filters).order_by().values(fk).annotate(c=Count("*")).values("c")
    return Coalesce(Subquery(q, output_field=IntegerField()), Value(0))


class SafeAdmin(admin.ModelAdmin):
    """No adding or hard deletes from Django Admin; editable fields are opted in per model."""
    editable: tuple = ()
    list_per_page = 50

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.concrete_fields if f.name not in self.editable] + list(self.readonly_fields)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


class ReadOnlyAdmin(SafeAdmin):
    def has_change_permission(self, request, obj=None):
        return False


# ---------- members and dogs ----------
@admin.register(User)
class UserAdmin(SafeAdmin):
    list_display = ("email", "first_name", "last_name", "role", "membership_status", "env", "deletion_scheduled_for", "created_at")
    list_filter = ("role", "membership_status", "env")
    search_fields = ("email", "first_name", "last_name", "user_id")
    ordering = ("-created_at",)
    actions = ("make_admin", "make_member")

    def _set_role(self, request, queryset, role):
        from apps.core.audit import record
        for user_id in queryset.values_list("pk", flat=True):
            try:
                change_role(request, user_id, role)
            except ApiError as exc:
                self.message_user(request, exc.detail, messages.ERROR)
                return
            record("admin.role.patch", 200, request.user.username, user_id)
        self.message_user(request, f"Role updated to {role}.")

    @admin.action(description="Make admin")
    def make_admin(self, request, queryset):
        self._set_role(request, queryset, "admin")

    @admin.action(description="Make member (keeps at least one admin)")
    def make_member(self, request, queryset):
        self._set_role(request, queryset, "member")


@admin.register(Dog)
class DogAdmin(SafeAdmin):
    editable = ("name", "breed", "date_of_birth")
    list_display = ("name", "breed", "owner_email", "is_deleted", "created_at")
    list_filter = ("is_deleted",)
    search_fields = ("name", "breed", "owner__email")
    list_select_related = ("owner",)
    ordering = ("-created_at",)

    @admin.display(description="Owner", ordering="owner__email")
    def owner_email(self, obj):
        return obj.owner.email if obj.owner_id else ""


# ---------- training ----------
@admin.register(Skill)
class SkillAdmin(SafeAdmin):
    editable = ("name", "description")  # order, unlock rules and levels change progression: kept to the app
    list_display = ("order", "name", "slug", "active", "default_unlocked", "requires_all_previous")
    list_filter = ("active", "default_unlocked")
    search_fields = ("name", "slug")
    ordering = ("order",)


@admin.register(Achievement)
class AchievementAdmin(ReadOnlyAdmin):
    list_display = ("title", "badge", "dog", "detail", "created_at")
    list_filter = ("badge",)
    search_fields = ("title", "badge", "dog__name", "user__email")
    list_select_related = ("dog",)
    ordering = ("-created_at",)


# ---------- community ----------
@admin.register(Pack)
class PackAdmin(ReadOnlyAdmin):
    """Approving or rejecting a draft pack notifies its members, so it stays in the app's Packs review."""
    list_display = ("name", "month", "status", "member_count", "created_at")
    list_filter = ("status", "month")
    search_fields = ("name",)
    readonly_fields = ("members",)
    ordering = ("-created_at",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n=count_of(PackMember, "pack_id"))

    @admin.display(description="Members", ordering="n")
    def member_count(self, obj):
        return obj.n

    @admin.display(description="Pack members")
    def members(self, obj):
        rows = PackMember.objects.filter(pack_id=obj.id).select_related("user").order_by("position")
        return format_html_join("", "<div>{} &lt;{}&gt;</div>", ((r.user.first_name, r.user.email) for r in rows)) or "—"


class PodMemberInline(admin.TabularInline):
    model = PodMember
    extra = 0
    can_delete = False
    fields = readonly_fields = ("user", "dog", "status", "joined_at", "left_at", "left_reason")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Pod)
class PodAdmin(SafeAdmin):
    editable = ("name", "objective")
    list_display = ("name", "skill_slug", "start_date", "capacity", "active_members", "cancelled", "auto_created")
    list_filter = ("cancelled", "auto_created", "category")
    search_fields = ("name",)
    inlines = (PodMemberInline,)
    ordering = ("-start_date",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n=count_of(PodMember, "pod_id", status="active"))

    @admin.display(description="Active members", ordering="n")
    def active_members(self, obj):
        return obj.n


# ---------- walks, assessments and bookings ----------
class BookingInline(admin.TabularInline):
    model = EventBooking
    extra = 0
    can_delete = False
    fields = readonly_fields = ("dog", "owner", "status", "paid", "amount_pence", "refunded", "attended", "reminder_sent")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Event)
class EventAdmin(SafeAdmin):
    """Capacity, time and cancellation (with refunds) are changed in the app's Walks & assessments tab."""
    editable = ("title", "description", "location")
    list_display = ("title", "kind", "start_at", "capacity", "booked", "cancelled")
    list_filter = ("kind", "cancelled")
    search_fields = ("title", "location")
    inlines = (BookingInline,)
    ordering = ("-start_at",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            n=count_of(EventBooking, "event_id", status__in=["confirmed", "pending_payment"]))

    @admin.display(description="Booked", ordering="n")
    def booked(self, obj):
        return obj.n


@admin.register(EventBooking)
class EventBookingAdmin(ReadOnlyAdmin):
    list_display = ("event", "dog", "owner", "status", "paid", "amount_pence", "refunded", "attended", "created_at")
    list_filter = ("status", "kind", "paid", "refunded")
    search_fields = ("dog__name", "owner__email", "event__title", "session_id")
    list_select_related = ("event", "dog", "owner")
    ordering = ("-created_at",)


# ---------- shop and payments ----------
class ProductForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        for f in ("price_pence", "stock"):
            if data.get(f) is not None and data[f] < 0:
                self.add_error(f, "Can't be negative")
        return data


@admin.register(ShopProduct)
class ShopProductAdmin(SafeAdmin):
    form = ProductForm
    editable = ("name", "description", "price_pence", "stock", "active", "members_only", "sort_order")
    list_display = ("name", "price_pence", "stock", "active", "members_only", "sort_order", "is_deleted")
    list_filter = ("active", "members_only", "is_deleted")
    search_fields = ("name", "id")
    readonly_fields = ("sizes",)
    ordering = ("sort_order",)

    def get_readonly_fields(self, request, obj=None):
        ro = super().get_readonly_fields(request, obj)
        if obj and ShopProductSize.objects.filter(product_id=obj.id).exists():
            ro.append("stock")  # sized products: stock is the sum of the sizes, edited per size in the app
        return ro

    @admin.display(description="Stock per size")
    def sizes(self, obj):
        rows = ShopProductSize.objects.filter(product_id=obj.id).order_by("position")
        return format_html_join(", ", "{} {}", ((r.size, r.stock) for r in rows)) or "No sizes"


class OrderForm(forms.ModelForm):
    status = forms.ChoiceField(choices=[(s, s) for s in ("paid", "processing", "dispatched", "fulfilled", "cancelled", "refunded")])
    note = forms.CharField(required=False, max_length=500, widget=forms.Textarea(attrs={"rows": 3}))

    class Meta:
        model = ShopOrder
        fields = ("status", "note")


@admin.register(ShopOrder)
class ShopOrderAdmin(SafeAdmin):
    """Same rule as the app's order update: status + note, and the customer is told when it's dispatched or fulfilled."""
    form = OrderForm
    editable = ("status", "note")
    list_display = ("created_at", "customer_name", "customer_email", "total_pence", "status")
    list_filter = ("status",)
    search_fields = ("customer_name", "customer_email", "session_id", "id")
    ordering = ("-created_at",)

    def save_model(self, request, obj, form, change):
        before = ShopOrder.objects.filter(pk=obj.pk).values_list("status", flat=True).first()
        ShopOrder.objects.filter(pk=obj.pk).update(status=obj.status, note=(obj.note or "").strip(), updated_at=timezone.now())
        if obj.status in ("dispatched", "fulfilled") and obj.status != before:
            notify(obj.user_id, f"Your Wild Hound order is {obj.status}.", "/shop/orders")


@admin.register(PaymentTransaction)
class PaymentAdmin(ReadOnlyAdmin):
    """Money records: read-only. Stuck hand-overs are retried from the app's admin (or by the 10-minute job)."""
    list_display = ("created_at", "kind", "user", "amount_cents", "currency", "status", "payment_status", "fulfilled", "refunded",
                    "receipt_attempts", "receipt_due", "receipt_sent")
    list_filter = ("kind", "status", "payment_status", "fulfilled", "refunded")
    search_fields = ("session_id", "user__email", "description", "stripe_payment_intent_id")
    list_select_related = ("user",)
    ordering = ("-created_at",)


# ---------- explore ----------
@admin.register(Adventure)
class AdventureAdmin(SafeAdmin):
    editable = ("title", "area", "terrain", "difficulty", "distance_km", "duration_hours", "dog_suitability", "description",
                "map_url", "active", "lat", "lng")
    list_display = ("title", "area", "difficulty", "active", "is_deleted", "created_at")
    list_filter = ("active", "difficulty", "is_deleted")
    search_fields = ("title", "area")
    ordering = ("-created_at",)

    def save_model(self, request, obj, form, change):
        if obj.map_url and not obj.map_url.strip().startswith("https://"):
            self.message_user(request, "Map link must start with https:// — not saved", messages.ERROR)
            return
        super().save_model(request, obj, form, change)


@admin.register(AdventureReview)
class ReviewAdmin(ReadOnlyAdmin):
    list_display = ("adventure", "user", "rating", "status", "created_at")
    list_filter = ("status", "rating")
    search_fields = ("text", "tip", "user__email", "adventure__title")
    list_select_related = ("adventure", "user")
    actions = ("approve", "reject")
    ordering = ("-created_at",)

    def has_change_permission(self, request, obj=None):
        return obj is None  # list + actions only; the review text is the member's own words

    @admin.action(description="Approve (publishes it and tells the author)")
    def approve(self, request, queryset):
        from apps.explore.reviews import decide
        n = sum(1 for r in queryset if decide(r.id, "approved"))
        self.message_user(request, f"Approved {n} review(s).")

    @admin.action(description="Reject (tells the author)")
    def reject(self, request, queryset):
        from apps.explore.reviews import decide
        n = sum(1 for r in queryset if decide(r.id, "rejected"))
        self.message_user(request, f"Rejected {n} review(s).")


@admin.register(WaitlistEntry)
class WaitlistAdmin(ReadOnlyAdmin):
    list_display = ("name", "email", "postcode", "dogs", "created_at", "removed")
    list_filter = ("removed",)
    search_fields = ("name", "email", "postcode")
    actions = ("remove",)
    ordering = ("created_at",)

    def has_change_permission(self, request, obj=None):
        return obj is None

    @admin.action(description="Remove from the waiting list")
    def remove(self, request, queryset):
        n = queryset.filter(removed=False).update(removed=True, removed_at=timezone.now())
        self.message_user(request, f"Removed {n} entr{'y' if n == 1 else 'ies'}.")


from apps.data.models import AccountAccess


@admin.register(AccountAccess)
class AccountAccessAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "event", "status", "actor", "target")
    list_filter = ("event", "status")
    search_fields = ("=actor", "=target")
