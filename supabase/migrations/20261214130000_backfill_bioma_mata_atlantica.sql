-- Backfill de trilhas.bioma = NULL para 'Mata Atlântica'
--
-- Motivação: auditoria geral de 187 trilhas aprovadas (14/12/2026) encontrou 33
-- trilhas com `bioma` nulo ("Desconhecido" no código). _lookup_bioma() não encontra
-- nenhuma linha em `biomas` pra esse nome e cai no fallback totalmente neutro
-- (chuva_penetracao=vento_penetracao=sol_penetracao=tolerancia_bioma=1.0) -- o valor
-- MAIS PERMISSIVO de todo o sistema, mais leniente até que "aberta" sem dossel (0.90).
-- Na prática, essas trilhas (quase todas pistas de DH/natural) eram tratadas como se
-- não tivessem mata nenhuma interceptando chuva/vento/sol -- oposto do problema do
-- Japi: aqui o risco é o sistema LIBERAR demais.
--
-- Todas as 33 trilhas afetadas ficam em RJ, MG, SP ou SC -- geograficamente Mata
-- Atlântica, sem exceção (serra fluminense, interior/serra de MG e SP, litoral de SC).
-- Por isso o backfill é direto, sem precisar tratar caso a caso.
--
-- IDs explícitos (não um UPDATE genérico WHERE bioma IS NULL) para não varrer
-- cadastros futuros que possam ter bioma nulo por outro motivo/região.

UPDATE trilhas SET bioma = 'Mata Atlântica'
WHERE bioma IS NULL
  AND id IN (
    '3c635a02-4e50-4333-8fc3-a4e583e3d478',
    'e97274a3-10fe-4eb4-ae71-5f304e3aefe0',
    'a89a3780-3ffa-48d3-8ecc-90c43f5fb07b',
    '2b9177cf-99ba-4f23-80e9-63bce27b9572',
    'bd041e40-754b-4d7f-a0a8-d21b7b14efd8',
    '90c47bf2-ff1f-45f9-a53d-f94c7aca8e51',
    '7916ac30-5b1a-48a0-badb-81682490bfef',
    '9c1e5f38-c49f-484e-a61c-b5236d7a264c',
    'ce9dbf5b-3033-448b-b34a-ef5c1d7d0ccb',
    '6a6e71d0-e6ce-442f-910e-71647803a8a8',
    '99ac8537-63ae-4998-9ea3-b8ad40bbebe6',
    '067ac6ff-3286-4f2b-98bf-95c67afd3e0e',
    '4714349d-f1fe-420b-abc5-6c871abc51be',
    '1e3e5e18-ba90-446b-a58e-8e44ada2444d',
    'acf0f7e8-1789-4d31-b9d7-be034d748d2c',
    '1eea627d-72bb-4f18-9a60-05a2b9651126',
    '06982954-7d80-46dc-bdf1-995dd799b744',
    '63eb1dce-f39f-4321-9686-b528add1f606',
    '258533e2-71be-40df-a93f-cb6eb3e2a835',
    '24ea677e-e5c0-4baf-9e1d-55a8e2d04b14',
    '69d88fd0-e2af-40dc-8581-713f41ca5149',
    '6950d0bf-c967-4916-a028-895023727602',
    '323db90a-b287-429d-9ba2-6894684e3cc0',
    '8078b50b-5fe0-434e-8c2a-94174204e8af',
    'eaab8d3e-40f1-41ac-9a35-3ba8485e6ffc',
    '696597b0-d869-4309-ab57-7f86d5f525b2',
    '6d42414d-ab14-4b3b-9755-8c8c1c96e99e',
    '60536403-d319-42df-9edb-529d87d7e200',
    '60133e26-9fad-4acc-b1ef-b4efb327e471',
    'd356f31c-3465-4983-b17c-3c6dba2d0d49',
    '5b7ded34-022e-4d78-9a32-8392f636eb18',
    '4c1ec6e5-814d-40cd-b760-0afb4c5049fc',
    'b79dad2b-2e0a-4a26-a8e5-aed37417d540'
  );
