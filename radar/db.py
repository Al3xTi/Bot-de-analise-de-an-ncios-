"""Banco de dados local (SQLite) com os anúncios e o histórico diário de cada um."""
import json
import sqlite3
from datetime import date
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS anuncios (
    id              TEXT PRIMARY KEY,      -- plataforma:id_original
    plataforma      TEXT NOT NULL,         -- Meta, TikTok, Google, Mercado Livre
    concorrente     TEXT NOT NULL,
    headline        TEXT,
    texto           TEXT,
    formato         TEXT,
    cta             TEXT,
    link            TEXT,
    oferta          TEXT,
    inicio          TEXT NOT NULL,         -- AAAA-MM-DD
    fim             TEXT,                  -- AAAA-MM-DD ou NULL se ativo
    ativo           INTEGER NOT NULL DEFAULT 1,
    variacoes       INTEGER NOT NULL DEFAULT 1,
    posicionamentos TEXT NOT NULL DEFAULT '[]',   -- lista JSON
    engajamento     REAL,                  -- 0 a 100, quando a plataforma informa
    imagens         TEXT NOT NULL DEFAULT '[]',   -- lista JSON de URLs ou caminhos locais
    comentarios     TEXT,
    bruto           TEXT,                  -- resposta original da coleta, para conferência
    ia              TEXT,                  -- análise de IA (JSON)
    ia_em           TEXT,
    roteiro         TEXT,                  -- roteiro gerado (JSON)
    criado_em       TEXT NOT NULL,
    atualizado_em   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS historico (
    anuncio_id TEXT NOT NULL,
    dia        TEXT NOT NULL,
    ativo      INTEGER NOT NULL,
    variacoes  INTEGER NOT NULL,
    score      INTEGER,
    PRIMARY KEY (anuncio_id, dia)
);
"""

CAMPOS = ["plataforma", "concorrente", "headline", "texto", "formato", "cta", "link", "oferta",
          "inicio", "fim", "ativo", "variacoes", "posicionamentos", "engajamento", "imagens",
          "comentarios", "bruto"]


class Banco:
    def __init__(self, caminho="dados/radar.db"):
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(caminho)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)

    # ---------- anúncios ----------
    def salvar(self, anuncio: dict):
        """Insere ou atualiza um anúncio, preservando a análise de IA e o roteiro já feitos."""
        hoje = date.today().isoformat()
        dados = dict(anuncio)
        for chave in ("posicionamentos", "imagens"):
            if not isinstance(dados.get(chave), str):
                dados[chave] = json.dumps(dados.get(chave) or [], ensure_ascii=False)
        if dados.get("bruto") is not None and not isinstance(dados["bruto"], str):
            dados["bruto"] = json.dumps(dados["bruto"], ensure_ascii=False)
        dados["ativo"] = 1 if dados.get("ativo", True) else 0
        existe = self.con.execute("SELECT 1 FROM anuncios WHERE id=?", (dados["id"],)).fetchone()
        valores = [dados.get(c) for c in CAMPOS]
        if existe:
            sets = ", ".join(f"{c}=?" for c in CAMPOS)
            self.con.execute(f"UPDATE anuncios SET {sets}, atualizado_em=? WHERE id=?",
                             valores + [hoje, dados["id"]])
        else:
            cols = ", ".join(["id"] + CAMPOS + ["criado_em", "atualizado_em"])
            marcas = ", ".join("?" * (len(CAMPOS) + 3))
            self.con.execute(f"INSERT INTO anuncios ({cols}) VALUES ({marcas})",
                             [dados["id"]] + valores + [hoje, hoje])
        self.con.commit()
        return not existe

    def todos(self, concorrente=None, plataforma=None, apenas_ativos=False):
        sql, args = "SELECT * FROM anuncios WHERE 1=1", []
        if apenas_ativos:
            sql += " AND ativo=1"
        if concorrente:
            sql += " AND concorrente=?"
            args.append(concorrente)
        if plataforma:
            sql += " AND plataforma=?"
            args.append(plataforma)
        return [self._dict(r) for r in self.con.execute(sql, args)]

    def um(self, anuncio_id):
        r = self.con.execute("SELECT * FROM anuncios WHERE id=?", (anuncio_id,)).fetchone()
        return self._dict(r) if r else None

    def guardar_ia(self, anuncio_id, analise: dict):
        self.con.execute("UPDATE anuncios SET ia=?, ia_em=? WHERE id=?",
                         (json.dumps(analise, ensure_ascii=False), date.today().isoformat(), anuncio_id))
        self.con.commit()

    def guardar_roteiro(self, anuncio_id, roteiro: dict):
        self.con.execute("UPDATE anuncios SET roteiro=? WHERE id=?",
                         (json.dumps(roteiro, ensure_ascii=False), anuncio_id))
        self.con.commit()

    def marcar_pausados(self, plataforma, concorrente, ids_vistos):
        """Anúncios que sumiram da coleta de hoje passam a ser pausados (fim = hoje)."""
        hoje = date.today().isoformat()
        ativos = self.con.execute(
            "SELECT id FROM anuncios WHERE plataforma=? AND concorrente=? AND ativo=1",
            (plataforma, concorrente)).fetchall()
        pausados = [r["id"] for r in ativos if r["id"] not in ids_vistos]
        for i in pausados:
            self.con.execute("UPDATE anuncios SET ativo=0, fim=COALESCE(fim, ?) WHERE id=?", (hoje, i))
        self.con.commit()
        return pausados

    # ---------- histórico ----------
    def registrar_dia(self, anuncio_id, ativo, variacoes, score=None, dia=None):
        dia = dia or date.today().isoformat()
        self.con.execute("INSERT OR REPLACE INTO historico VALUES (?,?,?,?,?)",
                         (anuncio_id, dia, 1 if ativo else 0, int(variacoes or 1), score))
        self.con.commit()

    def historico(self, anuncio_id):
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM historico WHERE anuncio_id=? ORDER BY dia", (anuncio_id,))]

    def reativacoes(self, anuncio_id):
        """Quantas vezes o anúncio voltou ao ar depois de ficar pausado."""
        dias = self.historico(anuncio_id)
        return sum(1 for a, b in zip(dias, dias[1:]) if not a["ativo"] and b["ativo"])

    def dia_anterior(self, anuncio_id, antes_de=None):
        antes_de = antes_de or date.today().isoformat()
        r = self.con.execute("SELECT * FROM historico WHERE anuncio_id=? AND dia<? ORDER BY dia DESC LIMIT 1",
                             (anuncio_id, antes_de)).fetchone()
        return dict(r) if r else None

    @staticmethod
    def _dict(r):
        d = dict(r)
        for chave in ("posicionamentos", "imagens"):
            d[chave] = json.loads(d.get(chave) or "[]")
        for chave in ("ia", "roteiro"):
            d[chave] = json.loads(d[chave]) if d.get(chave) else None
        d["ativo"] = bool(d["ativo"])
        return d
