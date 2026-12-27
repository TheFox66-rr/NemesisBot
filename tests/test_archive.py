import tempfile
import unittest
from pathlib import Path

from nemesis.archive import Archive
from nemesis.database import Database


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "archive.sqlite3")
        self.database.initialize()
        self.archive = Archive(self.database)

    def tearDown(self):
        self.directory.cleanup()

    def test_save_reopen_and_owner_isolation(self):
        number = self.archive.add(200, "fikir", "  Yeni fikir  ", "İçerik", "Python, PYTHON, iş", "https://example.com")
        reopened = Archive(Database(self.database.path))
        entry = reopened.get(200, number)
        self.assertEqual(entry.title, "Yeni fikir")
        self.assertEqual(set(entry.tags), {"python", "iş"})
        self.assertEqual(entry.status, "open")
        self.assertIsNone(reopened.get(201, number))
        self.assertEqual(reopened.list(201)[0], [])

    def test_search_title_body_tags_and_literal_sql_characters(self):
        target = self.archive.add(200, "not", "İŞ PLANI", "literal %_ ' OR 1=1 --", "strateji")
        self.archive.add(201, "not", "İŞ PLANI", "gizli içerik", "strateji")
        for query in ["iş planı", "%_", "' OR 1=1 --", "STRATEJİ"]:
            with self.subTest(query=query):
                self.assertEqual([row.id for row in self.archive.list(200, query=query)[0]], [target])
        self.assertEqual(self.archive.list(200, query="olmayan")[0], [])

    def test_pagination_no_duplicates_and_filters(self):
        ids = [self.archive.add(200, "not", f"Kayıt {i}", "İçerik", "teknik") for i in range(12)]
        first, more = self.archive.list(200, kind="not", tag="TEKNİK", status="open")
        second, more_second = self.archive.list(200, page=2)
        self.assertTrue(more)
        self.assertFalse(more_second)
        self.assertEqual([row.id for row in first + second], list(reversed(ids)))
        self.assertEqual(self.archive.list(200, kind="karar")[0], [])
        self.assertEqual(self.archive.list(200, status="closed")[0], [])

    def test_invalid_input_leaves_database_unchanged(self):
        cases = [
            ("not", " ", "İçerik", "", ""),
            ("not", "Başlık", " ", "", ""),
            ("yanlis", "Başlık", "İçerik", "", ""),
            ("not", "Başlık", "İçerik", "x" * 41, ""),
            ("not", "Başlık", "İçerik", "", "javascript:alert(1)"),
            ("not", "Başlık", "İçerik", "", "https://user:pass@example.com"),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.archive.add(200, *args)
        self.assertEqual(self.archive.list(200)[0], [])

    def test_edit_replaces_tags_preserves_identity_status_and_creation(self):
        number = self.archive.add(200, "not", "Eski", "İçerik", "eski", "https://example.com")
        self.archive.set_status(200, number, "closed")
        before = self.archive.get(200, number)
        self.assertTrue(self.archive.update(200, number, before, "karar", "Yeni", "Yeni metin", "yeni"))
        after = self.archive.get(200, number)
        self.assertEqual((after.id, after.kind, after.title, after.tags, after.url),
                         (number, "decision", "Yeni", ("yeni",), None))
        self.assertEqual((after.created_at, after.status), (before.created_at, "closed"))
        self.assertEqual(self.archive.list(200, tag="eski")[0], [])

    def test_foreign_owner_cannot_change_or_delete(self):
        number = self.archive.add(200, "not", "Özel", "İçerik", "etiket")
        before = self.archive.get(200, number)
        self.assertFalse(self.archive.update(201, number, before, "not", "Başlık", "Metin"))
        self.assertFalse(self.archive.set_status(201, number, "closed"))
        self.assertFalse(self.archive.delete(201, number, before))
        self.assertEqual(self.archive.get(200, number), before)

    def test_stale_edit_and_delete_are_rejected(self):
        from nemesis.archive import EntryChanged
        number = self.archive.add(200, "not", "Özel", "İçerik")
        before = self.archive.get(200, number)
        self.archive.set_status(200, number, "closed")
        with self.assertRaises(EntryChanged):
            self.archive.update(200, number, before, "not", "Yeni", "Yeni metin")
        with self.assertRaises(EntryChanged):
            self.archive.delete(200, number, before)
        self.assertIsNotNone(self.archive.get(200, number))

    def test_delete_cascades_and_is_safe_to_repeat(self):
        number = self.archive.add(200, "not", "Özel", "İçerik", "etiket")
        before = self.archive.get(200, number)
        self.assertTrue(self.archive.delete(200, number, before))
        self.assertFalse(self.archive.delete(200, number, before))
        with self.database.connect() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM archive_tags").fetchone()[0], 0)

    def test_invalid_edit_preserves_existing_content(self):
        number = self.archive.add(200, "not", "Özel", "İçerik", "etiket")
        before = self.archive.get(200, number)
        with self.assertRaises(ValueError):
            self.archive.update(200, number, before, "not", " ", "Yeni metin")
        self.assertEqual(self.archive.get(200, number), before)


class ArchiveInteractionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from nemesis.config import Settings
        self.directory = tempfile.TemporaryDirectory()
        path = Path(self.directory.name) / "test.sqlite3"
        self.database = Database(path)
        self.database.initialize()
        self.archive = Archive(self.database)
        self.settings = Settings("fake-token", 100, 200, 300, path)

    async def asyncTearDown(self):
        self.directory.cleanup()

    def interaction(self, user=200, channel=300):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock
        response = SimpleNamespace(is_done=Mock(return_value=False), send_message=AsyncMock())
        async def defer(**kwargs):
            response.is_done.return_value = True
        response.defer = AsyncMock(side_effect=defer)
        return SimpleNamespace(user=SimpleNamespace(id=user), guild_id=100, channel_id=channel,
                               response=response, followup=SimpleNamespace(send=AsyncMock()),
                               edit_original_response=AsyncMock())

    def modal(self):
        from nemesis.archive_commands import EntryModal
        modal = EntryModal(self.settings, self.archive, "not")
        modal.heading._value = "Özel kayıt"
        modal.body._value = "Gizli içerik"
        return modal

    async def test_modal_rechecks_user_and_channel_before_writing(self):
        for user, channel in [(201, 300), (200, 301)]:
            interaction = self.interaction(user=user, channel=channel)
            await self.modal().on_submit(interaction)
            self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])
        self.assertEqual(self.archive.list(200)[0], [])

    async def test_modal_saves_authorized_input_and_replies_privately(self):
        interaction = self.interaction()
        await self.modal().on_submit(interaction)
        self.assertEqual(len(self.archive.list(200)[0]), 1)
        self.assertTrue(interaction.followup.send.call_args.kwargs["ephemeral"])
        self.assertFalse(interaction.followup.send.call_args.kwargs["allowed_mentions"].everyone)

    def delete_view(self):
        from nemesis.archive_commands import DeleteView
        number = self.archive.add(200, "not", "Silme denemesi", "İçerik", "etiket")
        entry = self.archive.get(200, number)
        return DeleteView(self.settings, self.archive, entry)

    async def test_delete_cancel_and_timeout_keep_record(self):
        cancel_view = self.delete_view()
        await cancel_view.finish(self.interaction(), False)
        self.assertIsNotNone(self.archive.get(200, cancel_view.entry.id))
        self.assertTrue(all(button.disabled for button in cancel_view.children))
        timeout_view = self.delete_view()
        await timeout_view.on_timeout()
        await timeout_view.finish(self.interaction(), True)
        self.assertIsNotNone(self.archive.get(200, timeout_view.entry.id))

    async def test_delete_button_rechecks_authorization(self):
        view = self.delete_view()
        await view.finish(self.interaction(user=201), True)
        await view.finish(self.interaction(channel=301), True)
        self.assertIsNotNone(self.archive.get(200, view.entry.id))
        self.assertFalse(view.finished)
        view.stop()

    async def test_double_confirmation_deletes_once(self):
        import asyncio
        view = self.delete_view()
        await asyncio.gather(view.finish(self.interaction(), True), view.finish(self.interaction(), True))
        self.assertIsNone(self.archive.get(200, view.entry.id))
        self.assertTrue(view.finished)

    async def test_edit_modal_prefills_and_saves(self):
        from nemesis.archive_commands import EntryModal
        number = self.archive.add(200, "not", "Eski", "İçerik", "etiket")
        modal = EntryModal(self.settings, self.archive, "not", self.archive.get(200, number))
        self.assertEqual(modal.heading.default, "Eski")
        modal.heading._value = "Yeni başlık"
        modal.body._value = "Yeni metin"
        modal.tags._value = "yeni"
        modal.url._value = ""
        await modal.on_submit(self.interaction())
        self.assertEqual(self.archive.get(200, number).title, "Yeni başlık")
