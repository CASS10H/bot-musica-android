import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import main


class ReferenciaTests(unittest.TestCase):
    def test_aceita_qualquer_origem(self):
        for valor in ("https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b",
                      "spotify:track:0VjIjW4GlUZAMYd2vXMi3b",
                      "https://www.youtube.com/watch?v=abc",
                      "Artista - Faixa teste"):
            self.assertEqual(main.referencia_limpa(valor), valor.strip())

    def test_recusa_referencia_vazia_ou_opcao_de_linha_de_comando(self):
        for valor in ("", "   ", "--config=1"):
            with self.assertRaises(ValueError):
                main.referencia_limpa(valor)


class SpotDLMetadataTests(unittest.TestCase):
    def test_normalizes_song(self):
        song = main.normalize_song({
            "name": "Faixa teste", "artists": [{"name": "Artista A"}, "Artista B"],
            "duration": 184.9, "song_id": "abc", "album_name": "Disco",
        })
        self.assertEqual(song["titulo"], "Faixa teste")
        self.assertEqual(song["artista"], "Artista A, Artista B")
        self.assertEqual(song["duracao"], 184)
        self.assertEqual(song["album"], "Disco")

    def test_identify_invokes_save_only_and_parses_result(self):
        def fake_run(command, **kwargs):
            self.assertIn("save", command)
            self.assertIn("--save-file", command)
            self.assertFalse(kwargs.get("shell", True))
            output = Path(command[command.index("--save-file") + 1])
            output.write_text(json.dumps([{"name": "Faixa", "artists": ["Artista"], "duration": 120}]), encoding="utf-8")
            class Result:
                returncode = 0
                stdout = ""
            return Result()

        with patch.object(main.subprocess, "run", side_effect=fake_run):
            songs = main.identify("https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b")
        self.assertEqual(len(songs), 1)
        self.assertEqual(songs[0]["titulo"], "Faixa")


class SpotDLDownloadTests(unittest.TestCase):
    def test_baixar_executa_spotdl_download_e_devolve_arquivo(self):
        def fake_run(command, **kwargs):
            self.assertIn("download", command)
            self.assertIn("--format", command)
            self.assertFalse(kwargs.get("shell", True))
            template = Path(command[command.index("--output") + 1])
            destino = template.parent / "Artista - Faixa.mp3"
            destino.write_bytes(b"x" * 4096)
            class Result:
                returncode = 0
                stdout = ""
            return Result()

        with patch.object(main.subprocess, "run", side_effect=fake_run):
            arquivo = main.baixar("Artista - Faixa")
        self.assertTrue(arquivo.is_file())
        self.assertEqual(arquivo.suffix, ".mp3")

    def test_baixar_falha_quando_spotdl_nao_gera_audio(self):
        class Result:
            returncode = 0
            stdout = ""

        with patch.object(main.subprocess, "run", return_value=Result()):
            with self.assertRaises(RuntimeError):
                main.baixar("Artista - Faixa")

    def test_endpoint_download_entrega_arquivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "Faixa.mp3"
            arquivo.write_bytes(b"x" * 4096)
            with patch.object(main, "APP_TOKEN", "test-token"), \
                    patch.object(main, "baixar", return_value=arquivo):
                resposta = main.download(main.MediaRequest(url="qualquer referência"),
                                         "Bearer test-token")
        self.assertEqual(resposta.media_type, "audio/mpeg")
        self.assertEqual(Path(resposta.path).name, "Faixa.mp3")

    def test_endpoint_download_exige_token(self):
        with patch.object(main, "APP_TOKEN", "test-token"):
            with self.assertRaises(HTTPException) as ctx:
                main.download(main.MediaRequest(url="Artista - Faixa"), "Bearer errado")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_health_anuncia_download_habilitado(self):
        self.assertTrue(main.health()["download_enabled"])


if __name__ == "__main__":
    unittest.main()
