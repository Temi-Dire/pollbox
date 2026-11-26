from django.contrib import admin
from django.db.models import Count

from .models import Choice, EmailVerification, Poll, Vote


@admin.register(EmailVerification)
class EmailVerificationAdmin(admin.ModelAdmin):
    list_display = ['user', 'is_verified', 'code_sent_at', 'attempts']
    list_filter = ['is_verified']
    readonly_fields = ['code_hash']


# --- Polls -------------------------------------------------------------------

class ChoiceInline(admin.TabularInline):
    """Lets the admin add, rename or remove options right on the poll page."""
    model = Choice
    extra = 1
    fields = ['text', 'votes_so_far']
    readonly_fields = ['votes_so_far']

    @admin.display(description='Votes')
    def votes_so_far(self, choice):
        return choice.vote_count() if choice.pk else 0


class VoteInline(admin.TabularInline):
    model = Vote
    extra = 0
    fields = ['user', 'choice', 'created_at']
    readonly_fields = ['user', 'choice', 'created_at']
    can_delete = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Poll)
class PollAdmin(admin.ModelAdmin):
    list_display = ['question', 'creator', 'num_choices', 'num_votes', 'is_open', 'created_at']
    list_editable = ['is_open']
    list_filter = ['is_open', 'created_at']
    search_fields = ['question', 'creator__username']
    inlines = [ChoiceInline, VoteInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _choices=Count('choices', distinct=True),
            _votes=Count('votes', distinct=True),
        )

    @admin.display(description='Options', ordering='_choices')
    def num_choices(self, poll):
        return poll._choices

    @admin.display(description='Votes', ordering='_votes')
    def num_votes(self, poll):
        return poll._votes


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ['user', 'poll', 'choice', 'created_at']
    list_filter = ['poll']
    search_fields = ['user__username', 'poll__question']
