-- E-mail obrigatório no perfil e report por e-mail para todos (24/12/2026).
--
-- O app não tem mais o toggle de report: o script mtb_email_html.py manda para todo
-- perfil com e-mail (respeitando só notif_dias/notif_horarios). Esta migration deixa o
-- banco coerente com isso:
--   · profiles.email NOT NULL — o trigger handle_new_user copia auth.users.email, e
--     todo cadastro (e-mail/senha ou Google) traz e-mail. Em 24/12/2026, 0 de 125
--     perfis estavam sem e-mail.
--   · receber_email default true + backfill — a coluna perde o papel de opt-in, mas
--     fica true para quem ainda lê o campo (ex.: integrações antigas).

alter table public.profiles alter column email set not null;

alter table public.profiles alter column receber_email set default true;
update public.profiles set receber_email = true where receber_email is distinct from true;
