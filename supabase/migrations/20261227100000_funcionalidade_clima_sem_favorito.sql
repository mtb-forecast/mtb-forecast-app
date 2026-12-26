-- Interruptor do clima das trilhas sem favorito (scripts/clima_sem_favorito.py, 26/12/2026).
-- Linha ausente = ligado (scripts/funcionalidades.py).
INSERT INTO funcionalidades (chave, grupo, ordem, nome, descricao, onde_roda) VALUES
  ('clima_sem_favorito', 'Trilhas', 30, 'Clima das trilhas sem favorito',
   'Grava última chuva, chuva de ontem e hoje e previsão de 24h das trilhas que ninguém monitora. Na região de uma trilha monitorada copia o report do pipeline; fora dela usa o Open-Meteo (reserva WeatherAPI). Desligado, essas trilhas ficam só com a previsão do Hourly.',
   'Depois do pipeline e Hourly (a cada 4h)')
ON CONFLICT (chave) DO NOTHING;
