"""
Sincronizador de Chamadas Públicas do Mover Agent.

Este módulo lê o banco de dados do mover_agent para sincronizar
chamadas públicas detectadas automaticamente.
"""

import sqlite3
import json
import structlog
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from src.config.settings import get_settings

logger = structlog.get_logger(__name__)


class SincronizadorMover:
    """
    Sincroniza chamadas públicas do mover_agent para o fundep_score_ideation.
    
    O mover_agent monitora notícias e detecta novas chamadas públicas diariamente.
    Este sincronizador lê esses dados e os copia para o banco local.
    """
    
    def __init__(self):
        self.settings = get_settings()
        self.mover_db_path = self._encontrar_mover_db()
        self.local_db_path = self.settings.db_dir / "chamadas.db"
        self._inicializado = False
    
    def _encontrar_mover_db(self) -> Optional[Path]:
        """Encontra o banco de dados do mover_agent."""
        # Caminhos possíveis relativos ao projeto atual
        caminhos_possiveis = [
            self.settings.base_dir.parent / "mover_agent" / "db" / "mover_calls.db",
            Path.home() / "mover_agent" / "db" / "mover_calls.db",
        ]
        
        for caminho in caminhos_possiveis:
            if caminho.exists():
                logger.info("Banco mover_agent encontrado", path=str(caminho))
                return caminho
        
        logger.warning("Banco mover_agent não encontrado", 
                      caminhos_tentados=[str(p) for p in caminhos_possiveis])
        return None
    
    async def inicializar(self) -> None:
        """Inicializa o banco de dados local de chamadas."""
        if self._inicializado:
            return
        
        self.local_db_path.parent.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(str(self.local_db_path))
        cursor = conn.cursor()
        
        # Criar tabela de chamadas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chamadas_publicas (
                id TEXT PRIMARY KEY,
                titulo TEXT NOT NULL,
                url TEXT NOT NULL,
                descricao TEXT,
                linha_programa TEXT,
                areas_tematicas TEXT,
                valor_total TEXT,
                valor_por_projeto TEXT,
                prazo_submissao TEXT,
                requisitos_elegibilidade TEXT,
                status TEXT DEFAULT 'aberta',
                agencia TEXT,
                descoberto_em TEXT NOT NULL,
                sincronizado_em TEXT NOT NULL,
                fonte_mover INTEGER DEFAULT 1
            )
        """)
        
        # Criar tabela de controle de sincronização
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_control (
                id INTEGER PRIMARY KEY,
                ultima_sincronizacao TEXT NOT NULL,
                chamadas_sincronizadas INTEGER DEFAULT 0
            )
        """)
        
        conn.commit()
        conn.close()
        
        self._inicializado = True
        logger.info("Banco de chamadas inicializado", path=str(self.local_db_path))
    
    def obter_ultima_sincronizacao(self) -> Optional[datetime]:
        """Retorna a data/hora da última sincronização."""
        conn = sqlite3.connect(str(self.local_db_path))
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT ultima_sincronizacao FROM sync_control 
            ORDER BY id DESC LIMIT 1
        """)
        
        resultado = cursor.fetchone()
        conn.close()
        
        if resultado:
            return datetime.fromisoformat(resultado[0])
        return None
    
    def _registrar_sincronizacao(self, conn: sqlite3.Connection, count: int) -> None:
        """Registra uma sincronização no controle."""
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO sync_control (ultima_sincronizacao, chamadas_sincronizadas)
            VALUES (?, ?)
        """, (datetime.utcnow().isoformat(), count))
    
    async def sincronizar(self, horas_atras: int = 24) -> dict:
        """
        Sincroniza chamadas do mover_agent descobertas nas últimas N horas.
        
        Args:
            horas_atras: Buscar chamadas descobertas nas últimas N horas
            
        Returns:
            Dicionário com estatísticas da sincronização
        """
        if not self._inicializado:
            await self.inicializar()
        
        if not self.mover_db_path or not self.mover_db_path.exists():
            logger.warning("Mover DB não disponível, pulando sincronização")
            return {
                "sucesso": False,
                "erro": "Banco de dados do mover_agent não encontrado",
                "chamadas_novas": 0
            }
        
        # Conectar ao mover_agent (somente leitura)
        mover_conn = sqlite3.connect(f"file:{self.mover_db_path}?mode=ro", uri=True)
        mover_conn.row_factory = sqlite3.Row
        
        # Buscar chamadas recentes
        cutoff = (datetime.utcnow() - timedelta(hours=horas_atras)).isoformat()
        
        cursor = mover_conn.cursor()
        cursor.execute("""
            SELECT * FROM public_calls 
            WHERE discovered_at >= ? 
            AND (status = 'aberta' OR status IS NULL)
            ORDER BY discovered_at DESC
        """, (cutoff,))
        
        chamadas_mover = cursor.fetchall()
        mover_conn.close()
        
        if not chamadas_mover:
            logger.info("Nenhuma chamada nova encontrada no mover_agent")
            return {
                "sucesso": True,
                "chamadas_novas": 0,
                "chamadas_atualizadas": 0
            }
        
        # Inserir/atualizar no banco local
        local_conn = sqlite3.connect(str(self.local_db_path))
        novas = 0
        atualizadas = 0
        
        for chamada in chamadas_mover:
            try:
                cursor = local_conn.cursor()
                
                # Verificar se já existe
                cursor.execute("SELECT id FROM chamadas_publicas WHERE id = ?", 
                              (chamada['id'],))
                existe = cursor.fetchone()
                
                if existe:
                    # Atualizar
                    cursor.execute("""
                        UPDATE chamadas_publicas SET
                            titulo = ?,
                            descricao = ?,
                            prazo_submissao = ?,
                            status = ?,
                            sincronizado_em = ?
                        WHERE id = ?
                    """, (
                        chamada['title'],
                        chamada['description'],
                        chamada['deadline'],
                        chamada['status'] or 'aberta',
                        datetime.utcnow().isoformat(),
                        chamada['id']
                    ))
                    atualizadas += 1
                else:
                    # Inserir nova
                    cursor.execute("""
                        INSERT INTO chamadas_publicas (
                            id, titulo, url, descricao, valor_total,
                            prazo_submissao, requisitos_elegibilidade,
                            status, agencia, descoberto_em, sincronizado_em
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        chamada['id'],
                        chamada['title'],
                        chamada['url'],
                        chamada['description'],
                        chamada['funding_amount'],
                        chamada['deadline'],
                        chamada['eligibility'],
                        chamada['status'] or 'aberta',
                        chamada['agency'],
                        chamada['discovered_at'],
                        datetime.utcnow().isoformat()
                    ))
                    novas += 1
                    
            except Exception as e:
                logger.error("Erro ao sincronizar chamada", 
                            chamada_id=chamada['id'], erro=str(e))
        
        # Registrar sincronização
        self._registrar_sincronizacao(local_conn, novas + atualizadas)
        
        local_conn.commit()
        local_conn.close()
        
        logger.info("Sincronização concluída",
                   chamadas_novas=novas,
                   chamadas_atualizadas=atualizadas)
        
        return {
            "sucesso": True,
            "chamadas_novas": novas,
            "chamadas_atualizadas": atualizadas,
            "ultima_sincronizacao": datetime.utcnow().isoformat()
        }
    
    async def listar_chamadas_abertas(self) -> list[dict]:
        """
        Lista todas as chamadas públicas abertas.
        
        Returns:
            Lista de dicionários com dados das chamadas
        """
        if not self._inicializado:
            await self.inicializar()
        
        conn = sqlite3.connect(str(self.local_db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM chamadas_publicas 
            WHERE status = 'aberta'
            ORDER BY prazo_submissao ASC
        """)
        
        chamadas = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return chamadas
    
    async def buscar_chamada(self, chamada_id: str) -> Optional[dict]:
        """
        Busca uma chamada específica pelo ID.
        
        Args:
            chamada_id: ID da chamada
            
        Returns:
            Dicionário com dados da chamada ou None
        """
        if not self._inicializado:
            await self.inicializar()
        
        conn = sqlite3.connect(str(self.local_db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM chamadas_publicas WHERE id = ?", (chamada_id,))
        resultado = cursor.fetchone()
        conn.close()
        
        return dict(resultado) if resultado else None
    
    def precisa_sincronizar(self, horas_limite: int = 24) -> bool:
        """
        Verifica se é necessário sincronizar com base no tempo decorrido.
        
        Args:
            horas_limite: Sincronizar se última sync foi há mais de N horas
            
        Returns:
            True se precisa sincronizar
        """
        ultima = self.obter_ultima_sincronizacao()
        
        if not ultima:
            return True
        
        agora = datetime.utcnow()
        diferenca = agora - ultima
        
        return diferenca.total_seconds() > (horas_limite * 3600)
    
    async def obter_urls_novas_chamadas(self, horas_atras: int = 24) -> list[str]:
        """
        Obtém URLs de chamadas descobertas recentemente para re-indexação.
        
        Args:
            horas_atras: Considerar chamadas das últimas N horas
            
        Returns:
            Lista de URLs para scraping/indexação
        """
        if not self._inicializado:
            await self.inicializar()
        
        conn = sqlite3.connect(str(self.local_db_path))
        cursor = conn.cursor()
        
        cutoff = (datetime.utcnow() - timedelta(hours=horas_atras)).isoformat()
        
        cursor.execute("""
            SELECT url FROM chamadas_publicas 
            WHERE sincronizado_em >= ?
        """, (cutoff,))
        
        urls = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        return urls


# Instância singleton
_sincronizador: Optional[SincronizadorMover] = None


async def get_sincronizador() -> SincronizadorMover:
    """Obtém instância singleton do sincronizador."""
    global _sincronizador
    if _sincronizador is None:
        _sincronizador = SincronizadorMover()
        await _sincronizador.inicializar()
    return _sincronizador
