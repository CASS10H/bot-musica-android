// Cadastro do VYBE com convite de uso único.
//
// Deploy (dashboard ou CLI):
//   supabase functions deploy register-with-invite --project-ref fpqzxqkgkpkbykfceihb
//
// Variáveis fornecidas pela plataforma: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY.
// Não depende de funções do banco: a reserva do código é um único UPDATE com
// "usado_em is null" (atômico — dois cadastros simultâneos, um só ganha).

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

const normalizar = (valor: unknown) =>
  String(valor ?? "").trim().toUpperCase().replace(/\s+/g, "");

const texto = (valor: unknown, limite: number) => String(valor ?? "").trim().slice(0, limite);

// Mesma regra do public.normalizar_handle do banco: "Cássio Teste" -> "cassio_teste".
const normalizarHandle = (valor: string) =>
  valor.normalize("NFD").replace(/\p{Mn}+/gu, "").toLowerCase()
    .replace(/[^a-z0-9_.]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 20);

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  if (req.method !== "POST") return responder({ error: "Método não permitido." }, 405);

  let dados: Record<string, unknown>;
  try {
    dados = await req.json();
  } catch {
    return responder({ error: "Corpo da requisição inválido." }, 400);
  }

  const nome = texto(dados.name, 20);
  const email = texto(dados.email, 254).toLowerCase();
  const senha = String(dados.password ?? "");
  const convite = normalizar(dados.inviteCode);

  if (!/^[a-z0-9_.]{3,20}$/.test(normalizarHandle(nome))) {
    return responder({ error: "Use um nome de usuário com 3 a 20 letras, números, ponto ou sublinhado." }, 400);
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    return responder({ error: "E-mail inválido." }, 400);
  }
  if (senha.length < 8) return responder({ error: "A senha precisa ter pelo menos 8 caracteres." }, 400);
  if (!/^[A-Z0-9-]{6,20}$/.test(convite)) return responder({ error: "Código de convite inválido." }, 400);

  const admin = createClient(
    Deno.env.get("SUPABASE_URL") ?? "",
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "",
    { auth: { persistSession: false } },
  );

  const agora = new Date().toISOString();

  // Reserva o código antes de criar a conta: um único UPDATE condicional.
  const { data: reserva, error: erroReserva } = await admin
    .from("convites")
    .update({ usado_em: agora })
    .eq("codigo", convite)
    .is("usado_em", null)
    .or(`expira_em.is.null,expira_em.gt.${agora}`)
    .select("codigo");

  if (erroReserva) {
    console.error("reservar convite", erroReserva);
    return responder({ error: "Não foi possível validar o convite agora. Tente novamente." }, 500);
  }
  if (!reserva || reserva.length !== 1) {
    return responder({ error: "Código de convite inválido, já usado ou expirado." }, 403);
  }

  const { data: criado, error: erroCriacao } = await admin.auth.admin.createUser({
    email,
    password: senha,
    email_confirm: true,
    user_metadata: { name: nome },
  });

  if (erroCriacao || !criado?.user) {
    // A conta não nasceu: o convite volta a valer.
    await admin.from("convites").update({ usado_em: null, usado_por: null })
      .eq("codigo", convite).is("usado_por", null);
    const mensagem = erroCriacao?.message?.includes("already been registered")
      ? "Este e-mail já possui conta."
      : "Não foi possível criar a conta.";
    console.error("createUser", erroCriacao);
    return responder({ error: mensagem }, 400);
  }

  await admin.from("convites").update({ usado_por: criado.user.id }).eq("codigo", convite);

  return responder({ ok: true, userId: criado.user.id, name: nome, email });
});
