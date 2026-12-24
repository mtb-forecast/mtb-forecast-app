-- E-mail obrigatório no perfil e report por e-mail ligado por padrão (24/12/2026).
--
--   · profiles.email NOT NULL — o trigger handle_new_user copia auth.users.email, e
--     todo cadastro (e-mail/senha ou Google) traz e-mail. Em 24/12/2026, 0 de 125
--     perfis estavam sem e-mail.
--   · receber_email default true + backfill — o report passa a ser opt-out: todos
--     recebem, e quem não quiser desliga no /perfil → Alertas (botão explícito).
--     mtb_email_html.py continua filtrando receber_email=true.

alter table public.profiles alter column email set not null;

alter table public.profiles alter column receber_email set default true;
update public.profiles set receber_email = true where receber_email is distinct from true;
