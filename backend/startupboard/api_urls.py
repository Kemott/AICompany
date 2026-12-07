from django.urls import path

from agents import views


urlpatterns = [
    path('auth/session/', views.api_auth_session, name='api-auth-session'),
    path('auth/login/', views.api_auth_login, name='api-auth-login'),
    path('auth/logout/', views.api_auth_logout, name='api-auth-logout'),
    path('agents/', views.api_agents, name='api-agents'),
    path('shared-info/', views.api_shared_information, name='api-shared-information'),
    path(
        'shared-info/<int:information_id>/',
        views.api_shared_information_detail,
        name='api-shared-information-detail',
    ),
    path(
        'shared-info/changes/<int:change_id>/',
        views.api_shared_information_change,
        name='api-shared-information-change',
    ),
    path('conversations/', views.api_conversations, name='api-conversations'),
    path(
        'conversations/<int:conversation_id>/',
        views.api_conversation_detail,
        name='api-conversation-detail',
    ),
    path(
        'conversations/<int:conversation_id>/messages/',
        views.api_conversation_messages,
        name='api-conversation-messages',
    ),
]
