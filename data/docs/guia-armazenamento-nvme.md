# Guia de Armazenamento NVMe

Informações sobre os SSDs NVMe do catálogo e como instalá-los.

## SSDs do catálogo

- Kingston NV2 1TB: interface NVMe PCIe 4.0, com velocidade de leitura de até cerca de 3.500 MB/s.
- Samsung 980 1TB: interface NVMe PCIe 3.0, com velocidade de leitura de até cerca de 3.500 MB/s e desempenho consistente em escritas longas.

### PCIe 3.0 versus 4.0

Um SSD PCIe 4.0 funciona em um slot M.2 PCIe 3.0, mas fica limitado à velocidade do 3.0. Para jogos, a diferença prática entre os dois é pequena; ela é mais perceptível na cópia de arquivos muito grandes.

## Instalação

1. Localize o slot M.2 mais próximo do processador. Em geral, ele é ligado diretamente à CPU e é o mais rápido.
2. Remova o dissipador do slot M.2, se a placa tiver um, e retire a película plástica da almofada térmica.
3. Insira o SSD inclinado, a cerca de 30 graus, e prenda com o parafuso ou a trava da placa.
4. Recoloque o dissipador.

### Slots M.2 que desativam portas SATA

Em algumas placas-mãe, usar determinados slots M.2 desativa uma ou mais portas SATA, porque elas compartilham as mesmas linhas de dados. Consulte o manual da placa antes de combinar SSDs M.2 com HDs SATA.

## Configuração após a instalação

- O SSD novo não aparece no Windows Explorer até ser inicializado e formatado em "Gerenciamento de disco".
- Para instalar o sistema operacional no SSD, selecione-o como primeiro dispositivo de boot na BIOS.
- Não é necessário desfragmentar SSDs; o Windows aplica a otimização TRIM automaticamente.

## Durabilidade (TBW)

A durabilidade de um SSD é medida em TBW (terabytes escritos). Para o uso doméstico típico, com cerca de 20 a 50 GB escritos por dia, os SSDs de 1 TB do catálogo duram muitos anos antes de atingir o limite de TBW coberto pela garantia.
