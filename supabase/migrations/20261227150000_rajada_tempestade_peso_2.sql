-- Rajada prevista de 40 a 50 km/h passa a somar 2 pontos de risco (era 3).
-- Com 3, grip perfeito (1) + rajada de 40 km/h já dava 4 = MELHOR ESPERAR em trilha natural,
-- enquanto a regra das 12h (mtb_regras_previsao) e a dos 3 dias tratam 40–50 km/h como alerta.
-- No código, >= 40 km/h nunca sai DROP LIBERADO limpo e >= 50 km/h sempre sai MELHOR ESPERAR.
UPDATE veredicto_pesos SET peso = 2 WHERE fator = 'rajada_tempestade';
