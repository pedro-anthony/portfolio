---
date: '2026-12-13T20:30:00-03:00'
draft: false
title: 'Memória de Xbox em cima do Wine: o problema de endereçamento nas camadas de compatibilidade do GTA 6'
description: 'Como VIctory, LarpCity e companhia imitam a memória unificada do Xbox Series no PC, por que cada página de 64 KiB custava chamadas de sistema demais no Linux, e o que eu aprendi tentando resolver isso no meu fork.'
tags: ['games', 'engenharia reversa', 'rust', 'windows', 'linux', 'wine']
cover:
  image: 'cover.jpg'
  relative: true
  alt: 'Ilustração de uma grade de páginas de memória de 64 KiB passando por um chip escrito xmem até uma pilha de faixas de endereço, com uma seta tracejada vermelha marcada ERROR_INVALID_ADDRESS voltando para uma página com falha'
showToc: true
tocOpen: false
---

No [post sobre recomps, decomps e camadas de compatibilidade](/posts/recompilar-jogos/), eu expliquei que a camada de compatibilidade não traduz o código do jogo: ela roda o executável do console direto no processador do PC e reimplementa só aquilo que o jogo pede ao sistema. Foi assim que o GTA 6 de Xbox Series começou a rodar no PC, primeiro com o VIctory e depois com centenas de forks dele, como o [LarpCity](https://github.com/larpcity/larp), que hoje é um dos mais ativos.

Entre tudo que o jogo pede ao sistema, a memória é a parte mais traiçoeira. Ela não costuma quebrar com um erro claro na tela. O que ela faz é deixar o jogo lento de um jeito que parece aleatório, com quadros de 100, 300, 900 ms no meio de uma corrida pela cidade, ou fazer o jogo ler um ponteiro nulo dez minutos depois do erro de verdade.

Esse post explica como essas camadas lidam com o endereçamento de memória do console, o que eu tentei no meu fork para resolver o custo dele no Linux e como esse trabalho, que acabou mesclado no LarpCity sem o meu nome, funciona lá hoje.

## Como o console enxerga a memória

O Xbox Series tem 16 GB de memória unificada (UMA): o processador e a placa de vídeo usam os mesmos chips e, o mais importante aqui, os mesmos endereços. Se o jogo escreve um buffer de vértices no endereço `0x1d4a0000`, a GPU lê os vértices nesse mesmo endereço. Não existe "memória de vídeo" separada nem cópia entre as duas.

O jogo pede essa memória através do `xmem.dll`, uma biblioteca do sistema do console. A função principal, `XMemVirtualAlloc`, parece com o `VirtualAlloc` do Windows, mas aceita coisas que o Windows não conhece:

- **Quem acessa a memória:** só a CPU, só a GPU ou as duas, e com que permissão a GPU pode ler e escrever.
- **O tamanho da página:** 4 KiB, 64 KiB ou 2 MiB.
- **Limites de endereço:** a memória "32-bit" precisa ficar abaixo de 4 GiB, e o resto tem um limite de bits que o próprio pedido informa.

E tem um segundo nível, o das páginas físicas. O jogo pode reservar uma faixa de endereços sem nada por trás, pedir páginas físicas de 64 KiB separadamente (`XMemAllocatePhysicalPages`) e depois decidir em qual endereço cada página aparece (`XMemMapPhysicalPages`). A mesma página física pode aparecer em mais de um endereço ao mesmo tempo, e o jogo pode trocar uma página de lugar quando quiser.

O GTA 6 usa isso o tempo todo. O sistema de streaming, que carrega texturas e modelos enquanto o jogador anda pela cidade, remapeia páginas sem parar com a função `CopyPageMappingsBatchX`. No console, essa chamada entra na fila da GPU e mexe só nas tabelas de página da GPU. O jogo não espera por ela.

O PC não tem nada disso. O Windows tem memória virtual, claro, mas a CPU e a GPU têm espaços de endereço separados, e o sistema não oferece "páginas físicas" para um programa comum remapear à vontade. A camada de compatibilidade precisa imitar tudo isso com as ferramentas que o Windows oferece. No Linux, o Wine ainda imita o Windows por baixo, e é aí que o custo aparece.

## Primeiro problema: cada coisa no endereço certo

A primeira parte é a mais simples de explicar: o jogo espera que a memória caia em certas faixas de endereço, e se ela cair fora, o jogo quebra.

As flags do console não podem ser repassadas direto ao Windows, porque os bits significam outra coisa lá. O bit que no console pede páginas de 2 MiB, no Windows pede *large pages*, que exigem um privilégio especial do usuário. O bit de páginas de 64 KiB, no Windows, vira memória AWE. Então a camada limpa esses bits e traduz o pedido para o `VirtualAlloc2`, que aceita um parâmetro estendido com o endereço mínimo, o máximo e o alinhamento.

No LarpCity, a faixa de endereço sai desta função, em [`xmem.rs`](https://github.com/larpcity/larp/blob/main/crates/larp-hle/src/modules/xmem.rs):

```rust
/// The addresses XMem `flags` allow, first and last: the low 4 GiB for
/// 32-bit memory; else from 4 GiB (kept for 32-bit requests, which the
/// title's big pools would otherwise crowd out) up to 46 down to 40 bits
/// from the field at bit 12, or 40 bits without one ...
fn address_range(flags: u64) -> (usize, usize) {
    let bits = match (flags & ADDRESS_32BIT, flags >> 12 & 7) {
        (0, 0) => 40,
        (0, field) => 47 - field,
        _ => return (0, u32::MAX as usize),
    };
    (1 << 32, (1 << bits) - 1)
}
```

Resumindo: memória de 32 bits vai para baixo de 4 GiB; o resto vai de 4 GiB para cima, até 1 TiB (2⁴⁰) quando o pedido não diz nada. O limite de 1 TiB não é arbitrário. O construtor de BVH do jogo, a estrutura que o ray tracing usa, recusa qualquer endereço acima disso. E o "a partir de 4 GiB" existe para que os pools grandes do jogo não ocupem a faixa baixa, que é pequena e disputada.

{{< svg src="espaco-enderecos.svg" caption="Onde cada tipo de memória do jogo cai no espaço de endereços do processo." >}}

Disputada por quem? Pelo driver de vídeo. O jogo pede um heap de descritores de 185 MiB abaixo de 4 GiB, mas, quando ele faz isso, o driver da AMD (`amdxc64.dll`) já carregou e às vezes já tomou espaço demais lá embaixo. A solução do LarpCity é reservar um "colchão" de 512 MiB abaixo de 4 GiB *antes* de criar o dispositivo D3D12, só reserva, sem gastar memória de verdade. Se o pedido de 32 bits do jogo falhar, a camada libera o colchão e tenta de novo, agora com espaço garantido.

## Segundo problema: páginas físicas sem páginas físicas

A parte difícil é imitar as páginas físicas. O jeito que as camadas encontraram usa três peças do Windows 10 em diante:

- **Uma *section*** (`CreateFileMappingW`), apoiada no arquivo de paginação. Cada `XMemAllocatePhysicalPages` vira uma section, e cada página física do jogo é uma fatia de 64 KiB dela.
- **Placeholders** (`MEM_RESERVE_PLACEHOLDER`): reservas de endereço que podem ser divididas, juntadas e, principalmente, substituídas por uma view de section.
- **Views** (`MapViewOfFile3` com `MEM_REPLACE_PLACEHOLDER`): "mostrar estas fatias da section neste endereço". Mapear a mesma fatia em dois lugares é só criar duas views.

{{< svg src="paginas-fisicas.svg" caption="Cada página física é uma fatia de 64 KiB de uma section; mapear é pôr uma view de fatias consecutivas no lugar de um placeholder." >}}

Isso funciona, e tem uns detalhes que só aparecem com o jogo rodando. Os números de página que o jogo recebe contam quadros de 4 KiB, então o de uma página de 64 KiB é sempre múltiplo de 16. O jogo guarda esses números em 21 bits, como `número >> 4`, e reconstrói com `<< 4`: são no máximo 128 GiB de páginas, e a camada precisa respeitar esse formato. O jogo também pede 6,1 GiB de páginas físicas de uma vez. No Windows, uma section com commit é cobrada do limite de memória do sistema na hora, e num PC ocupado isso falha (erros 1450 e 1455). Nesse caso, o LarpCity cria a section só reservada e faz o commit de cada página quando ela é mapeada pela primeira vez.

## O preço: chamadas de sistema por página

O modelo de section e views está correto, mas cada página de 64 KiB que o jogo remapeia custa, no mínimo, tirar a view antiga (`UnmapViewOfFile2` ou `VirtualFree` preservando o placeholder) e mapear a nova (`MapViewOfFile3`). No Windows isso é rápido o suficiente. No Linux, cada uma dessas chamadas vira uma ida ao *wineserver*, o processo do Wine que guarda o mapa de memória de todos os processos, e segura um lock sobre o mapa de memória do processo inteiro enquanto isso.

No meu fork, o Victory, que eu rodava em Linux com Proton, uma RTX 3060 e um processador de 6 núcleos, eu medi o tamanho disso: nos trechos de streaming, o jogo pedia entre **10 mil e 25 mil remapeamentos de página a cada 5 segundos**. Essa era a principal fonte dos quadros de 100 a 900 ms.

## O que eu tentei no meu fork

### Tirar o mapeamento da thread do jogo

A primeira ideia foi copiar o que o console faz: deixar o `CopyPageMappings` retornar na hora e fazer o mapeamento numa thread nossa, na ordem certa em relação ao resto do trabalho da GPU. Um outro fork tinha medido quadros acima de 100 ms caindo de 51 para 14 com isso, numa máquina com Windows.

No meu PC não mudou nada: 117 quadros acima de 100 ms contra 115 antes. O motivo ficou claro olhando o log. A thread de mapeamento não dava conta das 10 a 25 mil páginas, ficava para trás, e as chamadas de mapeamento do próprio jogo precisavam esperar por ela, até 1,3 s a cada 5 s. O custo voltava para a thread do jogo. O problema não era *qual* thread fazia as chamadas, era a quantidade de chamadas.

### Uma tabela de páginas por software

Aí veio a pergunta certa: quem precisa que essas páginas estejam mapeadas de verdade na memória da CPU? Segundo a documentação do GDK, o `CopyPageMappings` não mexe nas tabelas de página da CPU do jogo, só nas da GPU. Então os únicos leitores desses endereços na CPU eram o próprio código da camada: a atualização de texturas, as cópias de buffer na hora de enviar trabalho para a GPU e alguns poucos escritores.

O desenho foi uma tabela de páginas em software (`VICTORY_GPU_PAGES`). Cada `CopyPageMappings` só registra "a página de destino X mostra a fatia Y da section Z" e não faz nenhuma chamada de sistema. Quando o código da camada precisa ler esses bytes, ele lê pela view da section inteira, consultando a tabela. Se uma thread do jogo tocar numa dessas páginas, o handler de exceção mapeia a página de verdade naquele momento.

O primeiro teste deixou o jogo **mais lento**: a mediana em pé, parado na cidade, foi de 38,9 para 50,7 ms. Precisei de uma build de diagnóstico com contadores novos para achar o motivo, que estava bem longe de onde eu procurava:

- a cada 5 segundos, o processo fazia cerca de **10 mil chamadas `VirtualQuery`**, somando **2,0 a 2,25 segundos**, algumas de 35 ms cada;
- essas consultas caíam perto de regiões de até 16 GB.

O caminho antigo cortava um placeholder de 64 KiB para cada página que mapeava. O caminho novo, sem chamadas de sistema, nunca cortava nada, então os placeholders gigantes do jogo ficavam inteiros. No Wine, um `VirtualQuery` perto de um bloco desses percorre gigabytes segurando aquele mesmo lock único do mapa de memória, e o resto da camada, como as consultas de *write watch* do heap de descritores, ficava esperando na fila do lock.

A correção foi pequena: quando uma página entra na tabela pela primeira vez, ela é cortada do placeholder, uma vez só. Os remapeamentos seguintes da mesma página continuam sem chamada de sistema.

| | antes da correção | depois da correção |
|---|---|---|
| Tempo em `VirtualQuery` a cada 5 s | 2,0–2,25 s | 50–80 ms |
| Cada consulta de write watch | 74 µs | 19 µs |
| Mediana em pé | 50,5 ms | 42,5 ms |
| p90 | 76,2 ms | 66,2 ms |
| Quadros acima de 100 ms (após o 1º minuto) | 142 | **47** |

Esses números são da build de diagnóstico, que é mais lenta que a release. Mesmo assim, 47 foi o menor número de quadros acima de 100 ms de todos os testes até ali; o melhor anterior era 71. Somada às outras mudanças daquela rodada, a tabela foi para a configuração padrão do fork, e o p90 das builds release caiu de 78,8 para 58,7 ms.

### Juntar páginas vizinhas, e o erro 487

A tabela resolvia o lado do `CopyPageMappings`, mas as chamadas `XMemMapPhysicalPages` do próprio jogo continuavam fazendo duas chamadas de sistema por página. A ideia seguinte (`VICTORY_MAP_COALESCE`) foi aproveitar que, dentro de um lote, muitas páginas são vizinhas: endereços consecutivos mostrando fatias consecutivas da mesma section podem virar uma view só, e placeholders livres lado a lado podem ser juntados (`MEM_COALESCE_PLACEHOLDERS`) antes de mapear. Um trecho de N páginas cairia de 2N chamadas para 2.

O jogo começou a fechar sozinho, com leituras nos endereços `0x8`, `0x78` e `0x398`: um ponteiro nulo mais um deslocamento. Reproduzir isso num teste rodando no Wine mostrou duas coisas sobre como o Wine trata placeholders:

- ele junta placeholders atravessando qualquer borda, até a fronteira entre duas reservas diferentes;
- ele recusa dividir ou juntar um trecho que começa ou termina no meio de um placeholder.

O jogo também divide e junta os próprios placeholders, com `VirtualFree`. Quando a minha junção atravessava uma borda criada pelo jogo, a junção seguinte que o jogo fazia começava no meio do meu placeholder maior e era recusada. O `XMemMapPhysicalPages` do jogo, em cima daquele trecho, agora cobria dois placeholders e falhava com `ERROR_INVALID_ADDRESS` (487). A função devolvia nulo, e o jogo, que no console nunca vê essa função falhar, seguia lendo através do ponteiro nulo.

A primeira correção foi registrar as bordas que o jogo cria e nunca atravessá-las. Mesmo assim, ainda sobraram 100 falhas por partida. Dessa vez era o meu próprio registro de "onde estão os placeholders livres" que ficava desatualizado: mapear dentro de um placeholder maior deixava o registro antigo no lugar, e cortar uma view não registrava o pedaço que sobrava. O código planejava uma divisão em cima do que, na verdade, eram vários placeholders.

A correção final foi parar de confiar no registro: antes de cada trecho de várias páginas, um passo novo pergunta ao sistema onde os placeholders realmente estão, divide o que sobra para fora, junta o que está dentro e confere de novo. Se não der para formar um placeholder só, o trecho é mapeado página por página, como antes.

Essa parte ficou atrás de uma chave, desligada por padrão. Quando eu fiz um levantamento dos outros forks, nenhum tinha um jeito seguro de juntar os mapeamentos do próprio jogo, o que batia com os crashes que eu tinha visto.

## Como o LarpCity resolve hoje

O trabalho do meu fork acabou entrando no LarpCity. Ele foi mesclado sem o meu nome, por escolha minha: na época, eu preferi ficar anônimo. O repositório do Victory se perdeu depois, mas as ideias continuam lá, e o LarpCity levou algumas delas mais longe.

### O pager do jogo não roda mais

A tabela de páginas por software levada ao extremo é não mapear nada. O LarpCity substitui inteiras as funções do pager de streaming do jogo ([`pager.rs`](https://github.com/larpcity/larp/blob/main/crates/larp-gpu/src/pager.rs)). No console, o pager entrega aos recursos faixas de endereço em duas janelas, uma para a CPU e uma para a GPU, e mapeia páginas do pool embaixo delas. No LarpCity, as duas janelas são a mesma arena de memória comum, com *write watch* como qualquer reserva normal, e nada é mapeado ou desmapeado nela: a camada só faz commit das páginas que o pager entregaria e decommit das que ele devolveria. O `CopyPageMappingsBatchX` nem chega a executar.

### Views que crescem juntando as vizinhas

Para o resto das páginas físicas, o `xmem.rs` junta views vizinhas que mostram fatias consecutivas da mesma section, até 64 páginas por view (`map_joined`). O comentário no código traz o número que justifica isso: na inicialização, o jogo mapeia o pool página por página, em 47.380 chamadas. Com uma view por página, o Wine fica com 50 mil views na lista do processo, e cada mudança de mapeamento seguinte custa de 0,3 a 0,4 ms só para percorrer essa lista.

O registro de placeholders do LarpCity segue a mesma lição do erro 487. O comentário diz literalmente que a crença nunca é confiável: se uma view é mapeada onde se acredita haver um placeholder exato e falha, ela é mapeada de novo depois da divisão que a crença tinha poupado. E páginas que o jogo remapeia para o mesmo lugar onde já estavam são ignoradas sem nenhuma chamada.

### A janela em que a memória some

Toda troca de mapeamento tem um instante em que a view antiga já saiu e a nova ainda não entrou. Se uma thread do jogo ler aquele endereço nesse instante, ela toma uma falha de acesso. O LarpCity cerca cada troca com `title_memory_remapping`: um handler de exceção segura quem cair nessa janela até a troca terminar.

O Wine tinha um caso pior, que só foi corrigido recentemente ([#6330](https://github.com/larpcity/larp/pull/6330)). Ao mapear uma view de uma section com commit, o Wine faz em dois passos: primeiro abre a memória vazia do placeholder para leitura e escrita, depois mapeia a section por cima. Nesse meio-tempo, uma thread lê zeros, e o que ela escreve se perde, sem falha nenhuma para o handler pegar. A correção foi criar, no Wine, as sections só reservadas e fazer o commit delas inteiras logo depois: uma view de section reservada fica fechada até a section estar lá.

### E a GPU?

Falta o outro lado da memória unificada: a GPU do PC não lê a memória do jogo. Para cada buffer que um draw usa, o LarpCity mantém uma cópia na memória do host e, antes de cada envio, atualiza só as páginas de 64 KiB que o jogo escreveu desde a última cópia. Nas reservas comuns, quem informa isso é o *write watch* do kernel. Nas views de páginas físicas, que não aceitam write watch, cada bloco copiado fica somente leitura, e a primeira escrita do jogo cai num handler que marca o bloco como sujo e devolve a permissão. O heap gráfico principal do jogo nem passa por aí: ele vira um buffer único na memória da placa, alimentado nos momentos em que o jogo avisa que escreveu um trecho dele.

A [FAQ do projeto](https://github.com/larpcity/larp/blob/main/docs/faq.md) resume a diferença: as camadas anteriores gastavam CPU e barramento PCIe comparando, protegendo e espelhando páginas a cada quadro.

## O que fica

A lição que eu levo disso tudo é que o custo quase nunca está onde parece. Mudar o mapeamento de thread não adiantou nada, porque o problema era a quantidade de chamadas. A tabela de páginas tirou as chamadas e deixou o jogo mais lento, porque o problema passou a ser o tamanho dos placeholders e um lock do Wine que nem aparecia no código. E as duas vezes que o jogo fechou sozinho vieram de confiar num registro próprio em vez de perguntar ao sistema o que ele realmente tinha.

O console foi desenhado para que o jogo mexa nas tabelas de página o tempo todo sem pagar nada por isso. No PC, e mais ainda no Linux, cada uma dessas mexidas tem um preço, e a maior parte do trabalho foi descobrir como não precisar fazer elas.
