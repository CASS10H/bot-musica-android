# VYBE 2.8.1 — foto de perfil e fundo

Entrega curta em cima da 2.8.0: agora o perfil tem **foto** e **fundo**.

## Como a foto sobe

O app não usa bucket de arquivos. A foto escolhida na galeria é recortada em
quadrado (192×192) e reduzida para JPEG no próprio aparelho, dentro do WebView,
antes de sair: um arquivo de 4 MB vira ~10–20 KB. Ela vai como data URL em
`profiles.avatar_url`, coluna que já existia, com a mesma permissão que já
salvava bio e privacidade. Resultado: a foto aparece para todo mundo — perfil,
feed, listas de pessoas, rankings.

A foto só é aceita em PNG, JPEG ou WebP, até 120.000 caracteres de data URL
(`social.AVATAR_MAX`). Passar disso devolve 413; endereço que não é imagem
(`http://…`, `data:text/html…`, SVG) devolve 400.

## Fundo do perfil

Duas origens:

- **Temas padrão** (Aurora, Entardecer, Oceano, Floresta, Vinho, Grafite) —
  identificadores (`tema:oceano`), custo zero de tráfego.
- **Imagem sua** — recortada em 16:9 (720×432) e reduzida antes de subir.

O fundo é a única parte que depende de uma coluna que **ainda não existe** na
nuvem (`profiles.cover`). O backend descobre isso sozinho no primeiro acesso
(`social._suporta_capa`, cacheado) e:

- se a coluna existir, salva e sincroniza para todos;
- se não existir, o app guarda a escolha no aparelho (`localStorage`, por @) e a
  tela avisa em uma linha: "Sem sincronização na nuvem para o fundo: ele fica
  neste aparelho."

Nada quebra e nada se perde. Para ligar a sincronização, basta criar a coluna:

```sql
alter table public.profiles add column if not exists cover text;
```

Depois disso o app passa a sincronizar sem atualização, porque a checagem é
feita em tempo de execução.

## Onde fica na tela

`Social → Meu perfil → Editar perfil` ganhou o grupo **Foto e fundo**, antes de
Informações pessoais: prévia redonda, "Escolher foto", "Usar iniciais", a faixa
de prévia do fundo, seis temas + "Sem fundo" e "Enviar imagem de fundo". Os dois
campos de arquivo são `<input type="file">` com `<label>` visível, então teclado
e leitor de tela chegam neles.

O herói do perfil aplica o fundo (gradiente do tema ou imagem com véu escuro
para o texto continuar legível) e os números ganham fundo próprio sobre a foto.

## Verificação

- `python -m unittest discover -s tests` → **363 testes OK**
  (`tests/test_social_foto_fundo.py`, 15 casos: validação de imagem, limites,
  temas, markup, CSS e o caminho do recorte).
- Harness CDP: 7 telas × 7 resoluções → **0 problemas**; envio de foto e de
  fundo exercitados com arquivos reais de canvas (foto 2.139 caracteres, fundo
  4.799), tema aplicado, salvamento e aviso de "fica neste aparelho" conferidos.

## Pendências reais

- Sincronizar o fundo depende da coluna `profiles.cover` (SQL acima).
- Fotos ficam no perfil como data URL: se um dia o volume crescer, o caminho é
  Supabase Storage e guardar só a URL.
- Sem zoom/arrastar no recorte: o corte é centralizado.
