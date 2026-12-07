# 13 · 论文晶格几何到主层 H00/H01

本阶段把论文给出的实空间晶格、基元位置和跃迁规则，编译为器件输运方向上的主层矩阵。它位于 model build 之后、wire/clean/ensemble 之前；输出 results/principal_layer.json，由 H1 门检查。求解器之后读取同一份编译模型，因此计算使用的块定义与此处封存的 H00/H01 一致。

此步骤不会根据“方格”“蜂窝”等名称猜参数。名称只能选择一个已明示的坐标约定；晶格常数、边界取向、基元位置、跃迁距离/矩阵及其论文出处都要由 spec 声明。

## 1. 输入：晶格向量、基元与跃迁壳层

在 spec/model.yaml 的 lattice 下增加 crystal。所有 vectors 与 sites.position 都是 Cartesian 坐标，单位取 meta.units.length；vectors 的每一行是一条超胞平移矢量。可以使用任意线性无关的超胞，包括把 oblique primitive cell 变换后的矩形/倾斜超胞。可选 axes 指明每条矢量对应 x/y/z 中哪个晶格轴，默认取前 dims 个轴；它必须与 targets.transport_axis 和 transverse_axes 指定的轴集合一致，顺序可以不同。

自定义几何的结构：

    lattice:
      dims: 2
      a: [1.0, 1.0]             # crystal resolver 会以各平移矢量的长度替换
      mapping:
        rule: explicit-crystal
        declared_powers: {x: 0, y: 0}
      crystal:
        axes: [x, y]               # 可省略；默认 x,y（dims=2）
        vectors: [[2.0, 0.0], [0.0, 1.0]]
        sites:
          - {id: A, position: [0.0, 0.0]}
          - {id: B, position: [1.0, 0.0]}
        orbitals_per_site: 1
        basis_order: [A, B]        # 必须与 basis.order 逐项相同，且顺序为 site-major
        shells:
          - distance: 1.0
            expr: -t
            coordination: 4
        source:
          kind: paper
          quote: "原文中关于晶格矢量、基元或跃迁的逐字描述"
          locator: "Sec. II, Fig. 1 caption"
          from_claim: "lattice_nn"
        principal_period_cells: 1

vectors 张成的半开超胞内，每个 site 的 Cartesian 位置必须唯一。必须显式给出 basis_order，且与 basis.order 一致，按 site-major、每 site 内 orbital 次序排序。每个 shell.distance 是该壳层的实空间键长；expr 是从每个起点 site 到该距离所有终点的同一局域轨道跃迁矩阵。标量会乘 orbitals_per_site 阶单位阵；矩阵写成 YAML 二维数组。程序枚举所有整数平移并核对距离、Hermitian 共轭跃迁及可选的无限晶格配位数。coordination 是每个 site 在该壳层应有的邻居数，可用于发现漏掉/多算的基元或跃迁。

site 的 onsite 可给标量或 orbitals_per_site 阶矩阵。全基底的 onsite 项仍可由 hamiltonian.terms/fields 给出，但不能含动量。crystal 与手写 hamiltonian.hoppings 不能混用。非零 orbital_B 暂不支持该晶格入口，因为 Peierls 相位需要与实际晶格路径一致地定义。

参数仍按常规规则在 hamiltonian.params 声明，含单位和来源。每个晶格输入必须有 source.kind、逐字 quote 和 locator；kind: paper 还必须用 from_claim 指向 spec/extracted.json 中 quote 与 locator 完全相同的一条断言。source 随模型哈希保存。它不替代 model-1 论文解释、PDF OCR 或 C1–C4 物理核验。

## 2. 内置坐标约定

内置 preset 只提供常用的超胞坐标和边界配位签名，不提供论文参数、宽度/长度或论文证据。hopping、bond_length 和 source 仍必填。

正方格点：

    crystal:
      preset: square
      bond_length: 1.0
      hopping: -t
      basis_order: [site0]
      source:
        kind: paper
        quote: "论文对方格点晶格常数和最近邻跃迁的逐字描述"
        locator: "Sec. II"
        from_claim: "square_lattice_nn"

蜂窝最近邻格点可选 zigzag 或 armchair 横向边界：

    crystal:
      preset: honeycomb_zigzag     # 或 honeycomb_armchair
      bond_length: 1.42
      hopping: -t
      basis_order: [s0, s1, s2, s3]
      source:
        kind: paper
        quote: "论文对蜂窝格点键长、方向或边缘的逐字描述"
        locator: "Fig. 1 and Sec. II"
        from_claim: "honeycomb_geometry"

honeycomb preset 使用四位点矩形超胞，sites 是超胞内的基底索引；device geometry 的 L/W 数值是超胞数，不是原子数。zigzag/armchair 名称只表示该 preset 明确列出的超胞与横向切边。其它晶格、其它边缘或不同方向请给出 vectors/sites/shells，不要仅改 preset 名称。

## 3. 建立主层矩阵

程序先从所有 hop 的输运位移 Rx 计算最小块周期，再与 crystal.principal_period_cells 取较大值：

    p = max(max_hop_abs_Rx, principal_period_cells, 1)

每个主层包含 p 个输运超胞，所有横向有限尺寸格点和全部基底轨道。H00 是一个主层内部的哈密顿量；H01 按以下约定定义：

    H[n, n+1] = H01
    H[n+1, n] = H01†

超出器件横向开边界的键删除；周期边界则按已声明的周期规则折回。独立枚举三层有限器件得到的完整哈密顿矩阵，必须与 H00/H01 的块三对角重建一致。结果 JSON 保存 H00、H01 的稀疏元素，行号到超胞/site/orbital 和 Cartesian 位置的映射，输入及代码哈希、块周期、重建误差和边缘配位检查。分离引线时也记录引线的 H00/H01 与界面耦合。

RGF 使用这些主层块；半无限引线通过 QEP 解 Bloch 因子和表面自能。该 JSON 因而明确给出了转移矩阵/QEP 表述所需的 H00 与 H01，不要求对 H01 求逆来构造中心区。

## 4. H1 的检查与阻断条件

H1 通过需要：

- 三层直接建模与块三对角重建在冻结阈值内一致；
- H00 Hermitian；
- 已声明 edge_coordination 时，实际开边界配位逐 site 匹配；
- 对实际引线能量，左右表面自能的 QEP 模态选择与矩阵求逆均成功；H01 的秩单独记录为诊断量，秩亏本身不判失败；
- spec、build/model.json、阈值、代码指纹和 ledger 封存哈希均为当前版本。

若 QEP 不能构造足够的有限模态或表面自能，先检查输运方向、基元、边界和 hopping 壳层。只有论文物理超胞及参数固定后，才能尝试增大 principal_period_cells，把多个超胞合成更宽主层；重建并重新通过 H1 后才能继续。不得通过删键、改边缘、虚构耦合或改容差让门变绿。H01 秩亏但实际 QEP 成功时可以继续；该秩会保留在证书中供诊断。

没有 lattice.crystal 的旧 k·p/route-A 模型仍生成代数 H00/H01 并核对矩阵重建，但 row_map 为空，报告明确标记未声明原子几何；不能把这类结果说成论文晶格几何已验证。

## 5. 支持边界

自定义入口支持 1–3 维、线性无关晶格超胞、多个基元 site、每 site 多轨道、器件轴与晶格轴的显式重排、任意轴对齐到器件整数坐标的 hoppings 与多个距离壳层。内置 square/honeycomb presets 目前限二维。边缘配位签名目前只对二维 ribbon 的 open 横向边界做自动比较；更高维或自定义边缘仍保存坐标和矩阵，但需要专门的几何断言。非零 orbital_B、非线性磁通规范、位点依赖的 Peierls 相位需要扩展后再使用此入口。
