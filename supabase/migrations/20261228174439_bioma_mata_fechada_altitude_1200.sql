-- Mata Atlântica fechada: a faixa de altitude (id=9, tolerancia_bioma=0.50, chuva_penetracao=0.50)
-- passa a valer a partir de 1200 m, não mais de 600 m.
--
-- Motivação (28/12/2026): a linha foi calibrada para a Serra da Mantiqueira / Campos do Jordão, mas
-- o corte em 600 m pegava o planalto paulista inteiro (São Paulo a 780 m, Cantareira 800–1100 m,
-- Atibaia, Mogi, Bragança, SJC/Jacareí) e Nova Friburgo: 37 das 46 trilhas monitoradas de mata
-- fechada. Com 0.50, a BAIXA ADERÊNCIA começava em 3.5 mm no solo (≈ 7 mm de chuva recente) e o
-- vermelho durava ~2,5 dias depois de uma pancada de 15 mm. O Japi já tinha saído dessa faixa por
-- override de cidade (20261214120000). Abaixo de 1200 m vale a linha geral (id=8: 0.70 / 0.55).
-- Continuam na faixa de altitude: Campos do Jordão, Vagalume/Gomeral (Pindamonhangaba) e Nova Lima.
-- A sensibilidade de cada trilha NÃO foi alterada (decisão do usuário: só a altitude).

UPDATE biomas
SET altitude_min = 1200
WHERE bioma = 'Mata Atlântica'
  AND exposicao = 'fechada'
  AND altitude_min = 600
  AND cidade IS NULL;
