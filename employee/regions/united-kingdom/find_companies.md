## 英国可用的名录和信号源（2026 年 12 月实测能直接读）

- **公司注册处（Companies House）高级搜索，找新公司最快**：按注册地址、成立日期、行业代码（SIC）筛，结果直接在页面里，例如曼彻斯特 2026 年 11 月以后成立的咖啡馆和餐厅：
  `https://find-and-update.company-information.service.gov.uk/advanced-search/get-results?registeredOfficeAddress=Manchester&incorporationFromDay=1&incorporationFromMonth=11&incorporationFromYear=2026&sicCodes=56102&status=active`
  （56102 是不卖酒的餐厅和咖啡馆；有酒牌的餐厅是 56101，要另查一次。）刚注册不等于已经开业，注册地址也常常是会计师的地址；要再找到官网或门店才入库。
- **餐饮、酒店、食品店：食品卫生评级的公开接口**。`AwaitingInspection` 是登记了、还没检查过的，可能是新开的店或刚换了老板，也可能登记已久，要再核开业时间。这里很多是个体户，发信前先分清：
  `curl -s -H 'x-api-version: 2' -H 'accept: application/json' 'https://api.ratings.food.gov.uk/Establishments?address=Leeds&ratingKey=AwaitingInspection&businessTypeId=1&pageSize=50'`
  （`businessTypeId=1` 是餐厅和咖啡馆。苏格兰用另一套评级，这个筛法不适用。）
- **制造商**：Made in Britain 会员名录，按行业翻页，每家会员页上有官网链接：`madeinbritain.org/members/sector/food-drink?page=2`。
- **在公开采购的机构**：Find a Tender 和 Contracts Finder 的数据接口，按日期取最新招标，再自己按标题筛：
  `https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?updatedFrom=2026-12-22T00:00:00&stages=tender&limit=50`
  `https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search?publishedFrom=2026-12-21T00:00:00&stages=tender&limit=50`
  **不要在这两个网站的搜索页网址后面加 `keywords=`**：它不起作用，填什么词都返回全部公告，看起来却像搜到了。
- **招聘网站多数挡程序**：Indeed、CV-Library、Adzuna 返回 403，Reed 时好时坏。改用网页搜索找「"公司名" 职位名」看摘要，或直接看公司官网的 Careers / Jobs / Vacancies 页。
