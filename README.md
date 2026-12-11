# 대동여지도 지역별 상호·주소

소상공인시장진흥공단이 공공데이터포털에 분기별로 공개하는 전국 상가(상권)정보를 시군구 단위로 압축합니다. 원본은 상호·지점명, 업종, 공개 영업장 주소와 좌표를 포함합니다. 영업 상태와 현장 정보에는 시차가 있습니다. [공공데이터포털 원본 및 이용허락범위](https://www.data.go.kr/data/15083033/fileData.do)

앱은 `v1/catalog.json`의 자료 기준일과 SHA-256을 확인한 뒤 필요한 지역 파일을 읽습니다. 이전 분기 파일도 해당 기준일 경로에서 사용할 수 있습니다. GitHub Actions는 매월 2일과 16일에 새 분기가 공개됐는지 확인합니다. 수동 갱신은 `python3 tools/update.py`로 실행합니다. 사용자의 검색어나 이동 기록을 이 저장소에 올리는 기능은 없습니다.

## 전국 보행로

`walk/2026-12-10/`은 대한민국의 보행 가능한 OpenStreetMap 도로를 경·위도 0.05도 단위로 나눈 파생 데이터베이스입니다. © OpenStreetMap contributors. 데이터 및 개별 지역 파일은 [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)으로 제공합니다. [출처와 이용 안내](https://www.openstreetmap.org/copyright) · [Geofabrik 한국 원본](https://download.geofabrik.de/asia/south-korea.html).

`tools/build-walk.py south-korea-261210.osm.pbf walk/2026-12-10`로 생성합니다. 도로의 좌표, 연결 노드 ID 및 입체교차 여부만 저장하며 장벽·통행 제한을 반영합니다. 원본에 없는 길과 통행 여건의 변경은 반영되지 않을 수 있습니다. index.json은 gzip 파일별 SHA-256입니다. 각 gzip 안에는 리틀엔디언 레코드(점 개수 uint16, 입체교차 플래그 uint8, 반복되는 OSM 노드 ID float64와 경도·위도 int32, 단위 10⁻⁶도)가 있습니다.
