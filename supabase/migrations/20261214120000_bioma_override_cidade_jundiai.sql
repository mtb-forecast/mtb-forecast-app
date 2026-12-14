-- Override geográfico do bioma Mata Atlântica fechada para a Serra do Japi (Jundiaí/SP)
--
-- Motivação: o split por altitude_min=600 em `biomas` (tolerancia_bioma=0.50) foi
-- calibrado para Serra da Mantiqueira / Campos do Jordão, onde o solo argiloso em
-- altitude drena mal (ver seção "Biomas" do CLAUDE.md). A Serra do Japi tem altitude
-- parecida (1027-1230m nas trilhas cadastradas) mas geologia diferente (solo_type
-- predominante preto/terra sobre granito-gnaisse), conhecida por drenar rápido mesmo
-- durante/pós chuva. Sem distinguir por local, toda trilha de Jundiaí caía na faixa
-- mais conservadora do sistema só por estar acima de 600m — em 14/12/2026, 4 das 8
-- trilhas do Japi estavam em "MELHOR ESPERAR" com acúmulo efetivo de só 1.6-2.2mm,
-- porque threshold_solo_descansado() e threshold_saturado() multiplicam o limiar por
-- fator_tolerancia(trail) = tolerancia_bioma × sensibilidade, e 0.50 reduzia esse
-- limiar demais pra essa geologia específica.
--
-- Implementação: nova coluna `cidade` em `biomas` (NULL = aplica a qualquer cidade,
-- comportamento inalterado pras demais trilhas). Quando preenchida, tem prioridade
-- sobre o split por altitude no lookup (_lookup_bioma em mtb-forecast.py).
--
-- Valores: os mesmos de chuva/vento/sol_penetracao da faixa SEM penalidade de
-- altitude (id=8, Mata Atlântica fechada altitude_min=NULL) — não inventamos
-- coeficientes novos de dossel, só removemos a penalidade de tolerancia_bioma
-- (0.50 → 0.70) que não se justifica pra essa geologia.

ALTER TABLE biomas ADD COLUMN IF NOT EXISTS cidade text DEFAULT NULL;

INSERT INTO biomas (bioma, exposicao, altitude_min, cidade, chuva_penetracao, vento_penetracao, sol_penetracao, tolerancia_bioma, ativo)
VALUES ('Mata Atlântica', 'fechada', NULL, 'Jundiaí', 0.55, 0.125, 0.015, 0.70, true)
ON CONFLICT DO NOTHING;
