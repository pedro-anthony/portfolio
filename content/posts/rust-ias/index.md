---
date: '2026-11-27T10:21:40-03:00'
draft: false
title: 'Por que Rust é o queridinho das IAs?'
description: 'Segurança de memória, um compilador que funciona como revisor e a onda de reescritas que vai do Discord ao kernel Linux, passando pelo unsafe e pela conversa com C.'
tags: ['rust', 'linux', 'IA', 'programação']
cover:
  image: 'cover.jpg'
  relative: true
  alt: 'Ilustração de um código escrito por IA passando pelo compilador rustc, que devolve um erro E0502, até virar um escudo com um check'
showToc: true
tocOpen: false
---

Em novembro, o CTO do Discord anunciou que o cliente inteiro do app, no desktop e no celular, está sendo reescrito em Rust. Alguns meses antes, o Bun, runtime de JavaScript, trocou 535 mil linhas de Zig por Rust numa migração feita quase toda por agentes de IA. E, desde o fim de 2025, o Rust deixou oficialmente de ser um "experimento" no kernel Linux.

Não é coincidência. O Rust já era a linguagem favorita de muita gente faz anos, mas foi com a popularização dos agentes de programação que ele virou a escolha padrão para reescrever software. Esse post tenta explicar por quê, e o que muda quando o código precisa conversar com o mundo em C, que continua aí.

## O problema que o Rust resolve

Linguagens como C e C++ dão ao programador controle total sobre a memória: ele decide quando alocar, quando liberar e quem pode ler ou escrever em cada pedaço dela. É isso que as torna rápidas, e é também a origem da maior parte das falhas de segurança graves em software. Ler fora dos limites de um array, usar um ponteiro depois de liberar a memória para onde ele aponta, liberar a mesma memória duas vezes: todos esses erros compilam sem nenhum aviso e só aparecem quando o programa roda, às vezes anos depois, na mão de um atacante.

Os números são parecidos em todo lugar. A Microsoft já disse que cerca de 70% das vulnerabilidades que ela corrige todo ano são problemas de segurança de memória, e o time do Chromium chegou à mesma proporção no navegador. Em 2024, a Casa Branca publicou um [relatório](https://bidenwhitehouse.archives.gov/oncd/briefing-room/2024/02/26/press-release-technical-report/) pedindo que a indústria migrasse para linguagens com segurança de memória.

O Rust resolve isso sem coletor de lixo, que é o que linguagens como Java, Go e C# usam. Em vez de checar a memória enquanto o programa roda, ele checa tudo na compilação. Cada valor tem um único dono, e o compilador acompanha quem está "emprestando" cada valor e por quanto tempo, através do *borrow checker*. Se o código pode acabar acessando memória inválida, ele simplesmente não compila.

O caso mais citado é o do Android. Desde 2019, o Google escreve o código novo do sistema em Rust em vez de C++. Em um [post de novembro de 2025](https://blog.google/security/rust-in-android-move-fast-fix-things/), o time de segurança contou que as falhas de memória ficaram abaixo de 20% do total de vulnerabilidades pela primeira vez, e que o código em Rust tem uma densidade de falhas desse tipo cerca de mil vezes menor que o código em C e C++.

## O compilador como revisor

E o que isso tem a ver com IA? Um modelo de linguagem escreve código que *parece* certo. Na maior parte das linguagens, o único jeito de descobrir se ele realmente funciona é rodar, testar e torcer para os testes cobrirem o caso que quebra. Em Rust, uma categoria inteira de erros é barrada antes disso, e o compilador explica exatamente o que está errado.

Um exemplo simples: guardar uma referência para o primeiro item de uma lista e depois adicionar um item novo nela.

```rust
fn main() {
    let mut nomes = vec![String::from("ferris")];
    let primeiro = &nomes[0];
    nomes.push(String::from("tux"));
    println!("{primeiro}");
}
```

O equivalente em C++, com um `std::vector`, compila sem reclamar. Só que, quando a lista cresce, ela pode ser realocada em outro lugar da memória, e `primeiro` passa a apontar para memória que já foi liberada. É um *use-after-free*, o tipo de bug que vira CVE. Em Rust, o compilador recusa o código e diz por quê:

```
error[E0502]: cannot borrow `nomes` as mutable because it is also borrowed as immutable
 --> src/main.rs:4:5
  |
3 |     let primeiro = &nomes[0];
  |                     ----- immutable borrow occurs here
4 |     nomes.push(String::from("tux"));
  |     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ mutable borrow occurs here
5 |     println!("{primeiro}");
  |                -------- immutable borrow later used here
```

Para um humano iniciante, isso é a famosa "briga com o borrow checker". Para um agente de IA, é perfeito: o erro aponta a linha, explica o problema e muitas vezes sugere a correção. O agente lê, corrige e compila de novo, sem precisar de ninguém olhando, e repete o ciclo até passar.

E não é só memória. O sistema de tipos do Rust também obriga a tratar erros (uma função que pode falhar devolve um `Result`, e o código não compila se o erro for ignorado), não tem `null` (um valor que pode não existir é um `Option`, que precisa ser checado antes de usar) e impede *data races*, quando duas threads mexem no mesmo dado ao mesmo tempo, também na compilação. Cada uma dessas regras é um erro a menos que a IA consegue cometer sem perceber.

Foi isso que tornou viável o caso do [Bun](https://www.infoq.com/news/2026/09/bun-AI-rewrite-zig-rust-4-months/). Segundo o relato de Jarred Sumner, criador do projeto, a tradução das cerca de 535 mil linhas de Zig foi feita em maio por uma frota de até 64 agentes do Claude rodando em paralelo, que passaram dias resolvendo milhares de erros de compilação até o código fechar. A versão 1.4, lançada em agosto, foi a primeira com o runtime inteiro em Rust, validada contra a suíte de testes do próprio Bun.

Isso não quer dizer que compilar seja o mesmo que estar certo. O compilador não sabe se a lógica do programa faz sentido, e agentes têm o vício de sair da briga com o borrow checker pelo caminho mais fácil: copiar tudo com `.clone()`, usar `.unwrap()` para ignorar erros ou envolver o problema num bloco `unsafe`. O próprio port do Bun foi [criticado](https://www.theregister.com/devops/2026/07/14/zig-creator-calls-buns-claude-rust-rewrite-unreviewed-slop/5270743) por estar cheio de `unsafe`, e o criador do Zig, Andrew Kelley, chamou o resultado de "slop não revisado". O compilador estreita bastante o espaço para erro, mas alguém ainda precisa revisar o que sai dele.

## A onda de reescritas

O Bun é só o exemplo mais extremo. Nos últimos anos, uma quantidade enorme de ferramentas foi escrita ou reescrita em Rust:

| Projeto | O que é | Antes |
|---|---|---|
| [uv](https://github.com/astral-sh/uv) e [Ruff](https://github.com/astral-sh/ruff) | Gerenciador de pacotes e linter de Python | pip, Flake8, Black (Python) |
| [fish](https://github.com/fish-shell/fish-shell) 4.0 | Shell | C++ |
| [sudo-rs](https://github.com/trifectatechfoundation/sudo-rs) e [uutils](https://github.com/uutils/coreutils) | `sudo` e utilitários básicos (`ls`, `cp`, `cat`...), padrão no Ubuntu desde a 25.10 | C |
| [Codex CLI](https://github.com/openai/codex) | Agente de programação da OpenAI | TypeScript |
| [Zed](https://github.com/zed-industries/zed) | Editor de código | (feito do zero em Rust) |
| [Bun](https://github.com/oven-sh/bun) | Runtime de JavaScript | Zig |

Parte disso é mérito da linguagem em si: binários rápidos, sem runtime pesado e fáceis de distribuir, e um gerenciador de pacotes, o Cargo, que é bem mais agradável que qualquer coisa do mundo C e C++. Mas a IA mudou a conta do custo. Reescrever um projeto grande sempre foi a decisão que todo engenheiro sênior manda evitar, porque leva anos e quase sempre introduz bugs novos. Quando boa parte da tradução mecânica pode ser feita por agentes, e o compilador barra os erros mais comuns dessa tradução, a reescrita deixa de ser um projeto de anos e passa a ser algo que um time pequeno consegue tocar.

## O Discord e a Phoenix

O Discord é um dos usuários mais antigos de Rust entre as empresas grandes. Em 2020, o time publicou um [post](https://discord.com/blog/why-discord-is-switching-from-go-to-rust) famoso explicando por que reescreveu em Rust o serviço que guarda quais mensagens cada usuário já leu: a versão em Go tinha picos de latência a cada dois minutos, causados pelo coletor de lixo, e a versão em Rust acabou com eles. Desde então, a empresa usa Rust em boa parte da infraestrutura e na parte de voz.

O que faltava era o app que as pessoas efetivamente usam. Hoje, o Discord no desktop é um app Electron, ou seja, um navegador Chromium inteiro empacotado com a interface, e no celular ele é feito em React Native. Os dois são famosos por consumir muita memória.

No dia 4 de novembro, o CTO Stanislav Vishnevskiy confirmou que isso está mudando. O projeto, chamado internamente de Phoenix, reescreve o cliente inteiro em Rust. De acordo com a [InfoQ](https://www.infoq.com/news/2026/11/discord-rust-rewrite-gpui-zed/):

- no desktop, o Electron sai e entra o [GPUI](https://www.gpui.rs/), o framework de interface acelerado por GPU que o time do Zed criou para o próprio editor;
- no celular, o React Native sai, e as telas passam a ser nativas de iOS e Android, compartilhando com o desktop um núcleo comum em Rust;
- no navegador, a interface continua em HTML, mas a lógica do app é compilada para WebAssembly.

> Nos primeiros builds internos, o app de desktop usa por volta de **290 MB de RAM com duas contas logadas** e abre quase instantaneamente, contra **5,5 segundos** da versão em Electron.

Vale lembrar que esses números vêm de builds iniciais divulgados pelo próprio Discord, que ainda não tem data para testes públicos. Também tem um custo: sem um navegador por baixo, o time precisa reconstruir coisas que o Chromium dava de graça, como layout de texto, suporte a leitores de tela e idiomas escritos da direita para a esquerda. A InfoQ não menciona uso de IA na Phoenix, mas o movimento é o mesmo do resto do mercado.

## Rust no kernel Linux

Se tem um lugar onde C reinou sozinho por mais de três décadas, é o kernel Linux. O suporte a Rust entrou na versão 6.1, em dezembro de 2022, como um experimento: dava para escrever drivers em Rust, mas sem nenhuma garantia de que isso ia continuar.

O caminho não foi tranquilo. Vários mantenedores resistiram à ideia de manter duas linguagens no mesmo projeto, houve discussões públicas bem acaloradas nas listas de e-mail e alguns desenvolvedores do lado do Rust chegaram a abandonar o projeto pelo desgaste. Ainda assim, os drivers foram chegando: o Nova, novo driver aberto para GPUs da NVIDIA, o Binder, sistema de comunicação entre processos do Android, e o driver da GPU dos Macs com Apple Silicon feito pelo projeto Asahi.

Em dezembro de 2025, no Maintainers Summit, o encontro anual dos principais mantenedores do kernel, o [consenso](https://lwn.net/Articles/1049831/) foi de que o experimento acabou e o Rust veio para ficar. Miguel Ojeda, que lidera o Rust for Linux, mandou um patch chamado literalmente "rust: conclude the Rust experiment". Segundo a [cobertura da DevClass](https://devclass.com/2025/12/15/rust-boosted-by-permanent-adoption-for-linux-kernel-code/), Greg Kroah-Hartman disse que os drivers em Rust estão se mostrando mais seguros que os em C, e Dave Airlie, mantenedor do subsistema gráfico (DRM), estimou que em cerca de um ano o subsistema deve passar a exigir Rust para drivers novos.

## unsafe e a conversa com C

Tem um detalhe que pode parecer contraditório. O kernel é cheio de coisas que o borrow checker não consegue verificar: ponteiros vindos do hardware, estruturas compartilhadas com código C, memória mapeada de dispositivos. Como um driver em Rust consegue mexer nisso tudo?

A resposta é o `unsafe`. Dentro de um bloco `unsafe`, o Rust libera algumas operações que normalmente proíbe, como acessar o conteúdo de um ponteiro cru ou chamar uma função escrita em C. Ao contrário do que o nome sugere, ele não desliga o compilador: o borrow checker e os tipos continuam valendo para o resto do código. O que muda é que, para essas operações específicas, quem garante que está tudo certo passa a ser o programador.

Para chamar C, basta declarar a função com `extern "C"`, e o Rust passa a usar as mesmas convenções de chamada e de layout de memória do C. Um exemplo com a `getenv`, da biblioteca padrão do C:

```rust
use std::ffi::{c_char, CStr};

unsafe extern "C" {
    fn getenv(nome: *const c_char) -> *const c_char;
}

fn variavel(nome: &CStr) -> Option<String> {
    // SAFETY: `nome` é uma string C válida, terminada em \0.
    let ptr = unsafe { getenv(nome.as_ptr()) };
    if ptr.is_null() {
        return None;
    }
    // SAFETY: o ponteiro não é nulo e aponta para uma string terminada em \0.
    Some(unsafe { CStr::from_ptr(ptr) }.to_string_lossy().into_owned())
}

fn main() {
    println!("{:?}", variavel(c"HOME"));
}
```

O padrão aqui é o mesmo usado no kernel: o `unsafe` fica confinado em pouquíssimas linhas, cada bloco vem com um comentário `// SAFETY:` explicando por que aquela operação é segura, e a função que sai de lá, `variavel`, é totalmente segura para quem usa. Ponteiro nulo vira `None`, a string C vira uma `String` do Rust, e ninguém do lado de fora precisa saber que tem C ali no meio.

No kernel, esse trabalho é dividido em camadas. Uma ferramenta chamada `bindgen` lê os headers em C e gera automaticamente as declarações `extern "C"` correspondentes. Em cima disso, o crate `kernel` constrói abstrações seguras para as APIs mais usadas (alocação de memória, locks, dispositivos), e é ali que se concentra o `unsafe`. O objetivo é que o driver em si, que fica no topo, não precise de nenhum bloco `unsafe`.

{{< svg src="camadas-kernel.svg" >}}

É isso que faz o Rust funcionar num projeto como o Linux. Não seria possível reescrever 30 milhões de linhas de C de uma vez, e ninguém está propondo isso. O que o `unsafe` e a interoperabilidade com C permitem é adotar a linguagem aos poucos, um driver de cada vez, com o código inseguro concentrado em pontos pequenos e fáceis de auditar, em vez de espalhado pelo projeto inteiro. Quando alguma coisa dá errado com a memória, o lugar onde procurar é bem mais óbvio.

É a mesma lógica que faz o Rust funcionar com IA, por sinal. Quanto mais do código fica do lado seguro, mais trabalho o compilador faz sozinho, e menos sobra para a revisão humana, que fica concentrada justamente nos trechos `unsafe` onde o compilador não alcança.
