히스토리메이커 완성 영상 검수 패키지 (v2.3.2 자동 배달)

이 폴더는 성재님 PC 의 히스토리메이커가 영상을 완성할 때마다 자동으로 올립니다.
(큰 MP4 는 올리지 않습니다 — 프레임·대본·보고서만)

먼저 볼 것   index.json                 최근 편 목록(최신이 앞): 제목·길이·유튜브 주소·폴더
그다음       <편>/검수보고.md            요약: 길이·장면·자막·목소리 점검·경고/오류
             <편>/검수보고.json          같은 내용 전체
             <편>/콘택트시트.jpg         프레임 12장을 한 장에 모은 그림 (한눈에 보기)
             <편>/frames/frame_01..12.jpg  15초 간격 원본 프레임 (1280px)
             <편>/대본.md               장면별 실제 대사
             <편>/유튜브_제목설명.txt     제목안·설명란·태그
             <편>/자막.srt              하단 자막(있을 때)
             <편>/썸네일.png
             <편>/제작로그.txt           제작 중 경고·오류만

주소      https://raw.githubusercontent.com/lsj1266/history-maker/cmd/sync/history_previews/index.json
          https://raw.githubusercontent.com/lsj1266/history-maker/cmd/sync/history_previews/<편>/검수보고.md
올리는 곳  engine/share.py (push_github → Git Data API, 한 편당 커밋 1개)
