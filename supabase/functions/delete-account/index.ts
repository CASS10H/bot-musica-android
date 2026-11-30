// Exclusão da conta VYBE (LGPD) — apaga o usuário do Supabase Auth.
//
// Deploy (dashboard ou CLI):
//   supabase functions deploy delete-account --project-ref fpqzxqkgkpkbykfceihb
//
// Variáveis fornecidas pela plataforma: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
// A função só apaga a conta de quem está autenticado no próprio JWT: o id sai do
// token verificado, nunca do corpo da requisição.

import { createClient } from "jsr:@supabase/supabase-js@2";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

const responder = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  if (req.method !== "POST") return responder({ error: "Método não permitido." }, 405);

  const autorizacao = req.headers.get("Authorization") ?? "";
  const token = autorizacao.replace(/^Bearer\s+/i, "").trim();
  if (!token) return responder({ error: "Entre na conta antes de excluir." }, 401);

  const url = Deno.env.get("SUPABASE_URL");
  const servico = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !servico) return responder({ error: "Função sem configuração." }, 500);

  const admin = createClient(url, servico, { auth: { persistSession: false } });

  // O token é do próprio usuário: getUser valida a assinatura e devolve o id real.
  const { data: usuario, error: falhaToken } = await admin.auth.getUser(token);
  const uid = usuario?.user?.id;
  if (falhaToken || !uid) return responder({ error: "Sessão inválida." }, 401);

  // As tabelas do app referenciam auth.users com "on delete cascade": apagar o
  // usuário leva junto perfil, ajustes, playlists, favoritos e histórico.
  const { error } = await admin.auth.admin.deleteUser(uid);
  if (error) return responder({ error: error.message }, 400);

  return responder({ ok: true });
});
