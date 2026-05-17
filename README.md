# pbf2parquet-poi

一个用于将OpenStreetMap PBF文件转换为Parquet格式的POI（兴趣点）数据处理工具。

## 功能特性

- 解析OSM PBF文件，提取POI数据
- 支持处理Node、Way、Relation三种OSM元素类型
- 自动识别POI分类和子分类
- 输出高效的Parquet列式存储格式
- 提供数据验证功能，确保输出质量
- 支持批量处理，内存友好

## 环境要求

- Python 3.8+
- uv（Python包管理器）

## 依赖库

- osmium - OSM数据处理
- pyarrow - Parquet文件读写
- pandas - 数据处理

## 安装

```bash
# 使用uv安装依赖
uv sync
```

## 使用方法

### 1. 下载OSM PBF文件

访问 [Geofabrik下载站](https://download.geofabrik.de/asia.html)，下载所需的OSM PBF文件。

例如下载中国或台湾地区的数据：
- China: `china-latest.osm.pbf`
- Taiwan: `taiwan-latest.osm.pbf`

### 2. 运行转换

```bash
# 基本用法
uv run python main.py --input <input_file.osm.pbf> --output <output_dir>

# 示例：转换台湾地区数据
uv run python main.py --input taiwan-260515.osm.pbf --output output

# 转换并验证输出
uv run python main.py --input taiwan-260515.osm.pbf --output output --verify

# 仅验证已有输出
uv run python main.py --verify --output output
```

### 3. 命令行参数

| 参数       | 说明                  | 默认值                   |
| ---------- | --------------------- | ------------------------ |
| `--input`  | 输入的OSM PBF文件路径 | 必填（除非使用--verify） |
| `--output` | 输出目录              | `output`                 |
| `--verify` | 验证输出文件          | False                    |

## 输出文件

转换完成后，输出目录包含两个Parquet文件：

### places.parquet

POI数据主表，包含以下字段：

| 字段             | 类型    | 说明                          |
| ---------------- | ------- | ----------------------------- |
| osm_id           | int64   | OSM元素ID                     |
| osm_type         | string  | 元素类型（node/way/relation） |
| name             | string  | POI名称                       |
| name_en          | string  | 英文名称                      |
| latitude         | float64 | 纬度                          |
| longitude        | float64 | 经度                          |
| category         | string  | 主分类                        |
| subcategory      | string  | 子分类                        |
| addr_street      | string  | 街道地址                      |
| addr_housenumber | string  | 门牌号                        |
| addr_city        | string  | 城市                          |
| addr_postcode    | string  | 邮编                          |
| addr_country     | string  | 国家                          |
| addr_state       | string  | 省/州                         |
| phone            | string  | 电话号码                      |
| website          | string  | 网站                          |
| email            | string  | 电子邮件                      |
| tags             | string  | 完整标签（JSON格式）          |

### category.parquet

分类统计表，包含以下字段：

| 字段        | 类型   | 说明              |
| ----------- | ------ | ----------------- |
| category    | string | 主分类            |
| subcategory | string | 子分类            |
| count       | int64  | 该分类下的POI数量 |

## 数据验证

使用`--verify`参数可执行以下验证检查：

1. **记录数量验证** - 确认输出记录数正确
2. **osm_id非空检查** - 确保所有记录都有有效的OSM ID
3. **osm_type非空检查** - 确保所有记录都有有效的类型
4. **Tags JSON有效性** - 验证tags字段为有效JSON
5. **分类一致性检查** - 验证places表与category表的统计数据一致
6. **坐标覆盖率检查** - 统计有效坐标的覆盖率
7. **联系方式字段检查** - 验证phone、website、email列存在，并统计覆盖率

## 分类优先级

工具按以下优先级识别POI主分类：

```
amenity > shop > tourism > leisure > office > craft > 
historic > healthcare > emergency > natural > place > 
building > landuse > highway > aeroway > railway > 
waterway > man_made > power > military > boundary
```

## 注意事项

- 处理大型PBF文件需要足够的磁盘空间
- 建议在存储空间充足的磁盘上执行转换操作
- 处理过程中会显示进度信息

## 示例输出

```
Input file: taiwan-260515.osm.pbf (123.4 MB)
>>> Processing ways...
>>> Processing relations...
[Progress] Flushed batch: 100000 records written (nodes: 85000, ways: 14000, relations: 1000)
Total records: 150000
  Nodes: 120000, Ways: 28000, Relations: 2000
Categories: 256
Output files:
  output/places.parquet (45.2 MB)
  output/category.parquet (0.1 MB)
```

## 许可证

MIT License
