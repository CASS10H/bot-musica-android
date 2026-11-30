// Login do VYBE pelo nome de usuário (@).
//
// A tela de acesso aceita "nome de usuário ou e-mail". O e-mail vai direto ao
// Auth; o @ precisa ser traduzido para o e-mail da conta — e isso só o servidor
// pode fazer (a tabela profiles esconde o perfil de quem não é o dono).
//
// Deploy:
//   supabase functions deploy login-with-handle --no-verify-jwt --project-ref fpqzxqkgkpkbykfceihb
//
// A senha nunca é comparada aqui: quem valida é o Auth (bcrypt + limite de
// tentativas). Esta função só descobre o e-mail e devolve a sessão quando o
// Auth aceita a senha. Nenhum e-mail é devolvido em caso de falha.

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

const ERRO_GENERICO = "Usuário ou senha incorretos.";

// Mesma regra do public.normalizar_handle do banco: "Cássio" -> "cassio".
const normalizarHandle = (texto: string) =>
  texto.trim().normalize("NFD").replace(/\p{Mn}+/gu, "").toLowerCase()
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

  const handle = normalizarHandle(String(dados.handle ?? "").replace(/^@/, ""));
  const senha = String(dados.password ?? "");
  if (!/^[a-z0-9_.-]{3,20}$/.test(handle) || senha.length === 0) {
    return responder({ error: "Informe seu nome de usuário e senha." }, 400);
  }

  const url = Deno.env.get("SUPABASE_URL") ?? "";
  const admin = createClient(url, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "", {
    auth: { persistSession: false },
  });

  const { data: perfil, error: erroPerfil } = await admin
    .from("profiles")
    .select("id")
    .eq("handle", handle)
    .maybeSingle();

  if (erroPerfil) {
    console.error("perfil", erroPerfil);
    return responder({ error: "Não foi possível entrar agora. Tente novamente." }, 500);
  }
  if (!perfil?.id) return responder({ error: ERRO_GENERICO }, 401);

  const { data: conta, error: erroConta } = await admin.auth.admin.getUserById(perfil.id);
  const email = conta?.user?.email ?? "";
  if (erroConta || !email) return responder({ error: ERRO_GENERICO }, 401);

  const auth = await fetch(`${url}/auth/v1/token?grant_type=password`, {
    method: "POST",
    headers: {
      apikey: Deno.env.get("SUPABASE_ANON_KEY") ?? "",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email, password: senha }),
  });
  const corpo = await auth.text();

  if (auth.status === 429) {
    return new Response(
      JSON.stringify({ error: "Muitas tentativas de login. Tente de novo em alguns minutos." }),
      { status: 429, headers: { ...CORS, "Content-Type": "application/json" } },
    );
  }
  if (!auth.ok) return responder({ error: ERRO_GENERICO }, 401);

  return new Response(corpo, {
    status: 200,
    headers: { ...CORS, "Content-Type": "application/json" },
  });
});
