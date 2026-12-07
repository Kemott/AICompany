import json
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from .models import (
    AIAgent,
    ChatConversation,
    ChatMessage,
    SharedInfoChange,
    SharedInformation,
)
from .services import render_agent_prompt


class AgentApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='founder',
            password='test-password',
        )
        self.payload = {
            'name': 'Ada',
            'role': 'CTO',
            'description': 'Odpowiada za technologię.',
            'instructions': 'Jesteś dyrektorem technologicznym.',
            'model_path': '',
            'gpu': 'auto',
            'context_size': 8192,
        }

    def test_agent_api_requires_authentication(self):
        response = self.client.get('/api/agents/')

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['detail'], 'Zaloguj się, aby zarządzać agentami.')

    def test_authenticated_user_can_create_and_list_own_agent(self):
        self.client.force_login(self.user)
        create_response = self.client.post(
            '/api/agents/',
            json.dumps(self.payload),
            content_type='application/json',
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(create_response.json()['name'], 'Ada')
        self.assertEqual(create_response.json()['gpu'], 'auto')
        self.assertEqual(create_response.json()['context_size'], 8192)

        agent = AIAgent.objects.get()
        self.assertEqual(agent.owner, self.user)
        self.assertEqual(agent.provider, 'bielik')

        list_response = self.client.get('/api/agents/')
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(
            [item['id'] for item in list_response.json()['agents']],
            [agent.id],
        )

    def test_agent_list_is_isolated_between_users(self):
        self.client.force_login(self.user)
        own_agent = AIAgent.objects.create(
            owner=self.user,
            name='Ada',
            role='CTO',
        )
        other_user = get_user_model().objects.create_user(
            username='another-founder',
            password='test-password',
        )
        AIAgent.objects.create(
            owner=other_user,
            name='Grace',
            role='CFO',
        )

        response = self.client.get('/api/agents/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item['id'] for item in response.json()['agents']],
            [own_agent.id],
        )

    def test_invalid_context_size_is_rejected(self):
        self.client.force_login(self.user)
        payload = {**self.payload, 'context_size': 1}

        response = self.client.post(
            '/api/agents/',
            json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AIAgent.objects.count(), 0)

    @override_settings(ALLOWED_HOSTS=['testserver', 'localhost', '127.0.0.1'])
    def test_login_uses_csrf_protected_session(self):
        client = Client(enforce_csrf_checks=True)
        host = 'localhost:5173'
        session_response = client.get('/api/auth/session/', HTTP_HOST=host)
        csrf_token = session_response.cookies['csrftoken'].value

        response = client.post(
            '/api/auth/login/',
            json.dumps({'username': 'founder', 'password': 'test-password'}),
            content_type='application/json',
            HTTP_HOST=host,
            HTTP_ORIGIN='http://localhost:5173',
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['authenticated'])
        self.assertEqual(response.json()['username'], 'founder')


class SharedInformationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='founder',
            password='test-password',
        )
        self.agent = AIAgent.objects.create(
            owner=self.user,
            name='Ada',
            role='CTO',
            instructions='Firma: {{shared:company_profile}}',
        )
        self.client.force_login(self.user)

    def test_shortcode_is_replaced_with_owner_information(self):
        information = SharedInformation.objects.create(
            owner=self.user,
            key='company_profile',
            content='AICompany tworzy narzędzia.',
        )

        prompt = render_agent_prompt(self.agent.instructions, [information])

        self.assertTrue(prompt.startswith('Firma: AICompany tworzy narzędzia.'))
        self.assertEqual(prompt.count('{{shared:company_profile}}'), 1)
        self.assertIn('[[shared.set key=nazwa_klucza]]', prompt)

    def test_owner_can_create_and_edit_shared_information(self):
        create_response = self.client.post(
            '/api/shared-info/',
            json.dumps({'key': 'company_profile', 'content': 'Profil firmy.'}),
            content_type='application/json',
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(create_response.json()['shortcode'], '{{shared:company_profile}}')

        information_id = create_response.json()['id']
        update_response = self.client.patch(
            f'/api/shared-info/{information_id}/',
            json.dumps({'content': 'Zaktualizowany profil.'}),
            content_type='application/json',
        )

        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(
            SharedInformation.objects.get(id=information_id).content,
            'Zaktualizowany profil.',
        )

    def test_shared_information_is_private_to_its_owner(self):
        other_user = get_user_model().objects.create_user(
            username='another-founder',
            password='test-password',
        )
        information = SharedInformation.objects.create(
            owner=other_user,
            key='secret',
            content='Nie dla tego użytkownika.',
        )

        response = self.client.get('/api/shared-info/')
        edit_response = self.client.patch(
            f'/api/shared-info/{information.id}/',
            json.dumps({'content': 'Zmiana'}),
            content_type='application/json',
        )

        self.assertEqual(response.json()['items'], [])
        self.assertEqual(edit_response.status_code, 404)

    def test_chat_cannot_use_another_users_agent(self):
        other_user = get_user_model().objects.create_user(
            username='another-founder',
            password='test-password',
        )
        other_agent = AIAgent.objects.create(
            owner=other_user,
            name='Grace',
            role='CFO',
        )

        with patch('agents.services.BielikModel') as model_factory:
            response = self.client.post(
                '/api/conversations/',
                json.dumps({'agent_id': other_agent.id, 'message': 'Poufne pytanie'}),
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 404)
        model_factory.assert_not_called()

    def test_agent_edits_require_approval_and_update_shared_information(self):
        information = SharedInformation.objects.create(
            owner=self.user,
            key='company_profile',
            content='Stary profil.',
        )
        conversation_response = self.client.post(
            '/api/conversations/',
            json.dumps({'agent_id': self.agent.id}),
            content_type='application/json',
        )
        conversation_id = conversation_response.json()['conversation']['id']
        model = Mock()
        model.generate.return_value = (
            'Proponuję aktualizację.\n'
            '[[shared.set key=company_profile]]Nowy profil.[[/shared.set]]'
        )

        with (
            patch('agents.services._model_entries', {}),
            patch('agents.services.BielikModel', return_value=model),
        ):
            response = self.client.post(
                f'/api/conversations/{conversation_id}/messages/',
                json.dumps({'message': 'Zaktualizuj profil.'}),
                content_type='application/json',
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn('Stary profil.', model.generate.call_args.args[0][0].content)
        self.assertEqual(
            response.json()['assistant_message']['content'],
            'Proponuję aktualizację.',
        )
        proposal = SharedInfoChange.objects.get()
        self.assertEqual(proposal.status, SharedInfoChange.Status.PENDING)
        self.assertEqual(information.content, 'Stary profil.')

        approval_response = self.client.post(
            f'/api/shared-info/changes/{proposal.id}/',
            json.dumps({'action': 'approve'}),
            content_type='application/json',
        )

        self.assertEqual(approval_response.status_code, 200)
        information.refresh_from_db()
        self.assertEqual(information.content, 'Nowy profil.')
        self.assertEqual(
            proposal.__class__.objects.get(id=proposal.id).status,
            SharedInfoChange.Status.APPROVED,
        )

    def test_conversation_messages_are_saved_and_restored_for_the_model(self):
        create_response = self.client.post(
            '/api/conversations/',
            json.dumps({'agent_id': self.agent.id}),
            content_type='application/json',
        )
        conversation_id = create_response.json()['conversation']['id']
        model = Mock()
        model.generate.side_effect = ['Pierwsza odpowiedź.', 'Druga odpowiedź.']

        with (
            patch('agents.services._model_entries', {}),
            patch('agents.services.BielikModel', return_value=model),
        ):
            first_response = self.client.post(
                f'/api/conversations/{conversation_id}/messages/',
                json.dumps({'message': 'Pierwsze pytanie.'}),
                content_type='application/json',
            )
            second_response = self.client.post(
                f'/api/conversations/{conversation_id}/messages/',
                json.dumps({'message': 'Drugie pytanie.'}),
                content_type='application/json',
            )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        second_generation = model.generate.call_args_list[1].args[0]
        self.assertEqual(
            [message.role for message in second_generation],
            ['system', 'user', 'assistant', 'user'],
        )
        self.assertEqual(
            [message.content for message in second_generation[1:]],
            [
                'Pierwsze pytanie.',
                'Pierwsza odpowiedź.',
                'Drugie pytanie.',
            ],
        )

        detail_response = self.client.get(f'/api/conversations/{conversation_id}/')
        self.assertEqual(
            [item['role'] for item in detail_response.json()['messages']],
            ['user', 'assistant', 'user', 'assistant'],
        )
        self.assertEqual(ChatMessage.objects.count(), 4)
        self.assertEqual(ChatConversation.objects.get().title, 'Pierwsze pytanie.')

    def test_stale_agent_proposal_is_not_applied(self):
        information = SharedInformation.objects.create(
            owner=self.user,
            key='company_profile',
            content='Wartość bazowa.',
        )
        proposal = SharedInfoChange.objects.create(
            owner=self.user,
            agent=self.agent,
            key='company_profile',
            proposed_content='Zmiana agenta.',
            base_exists=True,
            base_content='Wartość bazowa.',
        )
        information.content = 'Zmiana właściciela.'
        information.save()

        response = self.client.post(
            f'/api/shared-info/changes/{proposal.id}/',
            json.dumps({'action': 'approve'}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 409)
        information.refresh_from_db()
        proposal.refresh_from_db()
        self.assertEqual(information.content, 'Zmiana właściciela.')
        self.assertEqual(proposal.status, SharedInfoChange.Status.CONFLICT)

        dismiss_response = self.client.post(
            f'/api/shared-info/changes/{proposal.id}/',
            json.dumps({'action': 'reject'}),
            content_type='application/json',
        )

        self.assertEqual(dismiss_response.status_code, 200)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, SharedInfoChange.Status.REJECTED)
