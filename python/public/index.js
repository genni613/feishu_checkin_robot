let lang = window.navigator.language;
console.log(lang);

const seatsContainer = document.getElementById('seatsContainer');
const message = document.getElementById('message');

// ========== 免登相关 ==========

function apiAuth() {
    if (!window.h5sdk) {
        console.log('invalid h5sdk')
        alert('please open in feishu')
        return
    }

    fetch(`/get_appid`)
        .then(response1 => response1.json())
        .then(res1 => {
            console.log("get appid succeed: ", res1.appid);
            window.h5sdk.error(err => {
                throw('h5sdk error:', JSON.stringify(err));
            });
            window.h5sdk.ready(() => {
                console.log("window.h5sdk.ready");
                const redirectUri = window.location.href.split('?')[0].split('#')[0];
                console.log("redirect_uri:", redirectUri);

                tt.requestAccess({
                    appID: res1.appid,
                    redirectUri: redirectUri,
                    scopeList: [],
                    success(res) {
                        console.log("getAuthCode succeed");
                        fetch(`/callback?code=${res.code}`)
                            .then(response2 => response2.json())
                            .then(res2 => {
                                console.log("getUserInfo succeed");
                                showUser(res2);
                            })
                            .catch(function (e) { console.error(e) });
                    },
                    fail(err) {
                        console.log(`getAuthCode failed, err:`, JSON.stringify(err));
                    }
                })
            })
        })
        .catch(function (e) {
            console.error(e)
        })
}

function showUser(res) {
    console.log("user info:", res);
    // 加载座位
    loadSeats();
}

// ========== 座位相关 ==========

// 执行签到
async function doCheckin() {
    const checkinMsg = document.getElementById('checkinMessage');
    checkinMsg.textContent = '签到中...';
    checkinMsg.style.color = '#00d4ff';

    try {
        const res = await fetch('/api/seat-checkin', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        const data = await res.json();

        if (data.success) {
            checkinMsg.textContent = data.message;
            checkinMsg.style.color = '#00b628';
            // 刷新座位
            loadSeats();
        } else {
            checkinMsg.textContent = data.message;
            checkinMsg.style.color = '#f5a45';
        }
    } catch (err) {
        console.error('签到失败:', err);
        checkinMsg.textContent = '签到失败，请重试';
        checkinMsg.style.color = '#f5a45';
    }
}

// 显示提示消息
function showMessage(text, isSuccess) {
    message.textContent = text;
    message.className = `message ${isSuccess ? 'success' : 'error'}`;
    setTimeout(() => {
        message.className = 'message';
    }, 3000);
}

// 获取并渲染座位
async function loadSeats() {
    try {
        const res = await fetch('/api/seats');
        const data = await res.json();
        if (!data.success) throw new Error(data.message);

        seatsContainer.innerHTML = '';

        // 在座位容器开头添加舞台
        const stageElement = document.createElement('div');
        stageElement.className = 'stage-row';
        stageElement.innerHTML = `
          <svg viewBox="0 0 300 50" xmlns="http://www.w3.org/2000/svg">
            <rect class="screen-stage" x="10" y="15" width="280" height="30" rx="3"/>
            <text class="screen-text" x="150" y="32">STAGE</text>
          </svg>
        `;
        seatsContainer.appendChild(stageElement);

        // 创建座位网格wrapper容器（支持滑动）
        const seatsGridWrapper = document.createElement('div');
        seatsGridWrapper.className = 'seats-grid-wrapper';
        seatsContainer.appendChild(seatsGridWrapper);

        // 把一维数组按行分组（恢复网格布局）
        const seatGroups = {};
        data.data.forEach(seat => {
            if (!seatGroups[seat.row]) {
                seatGroups[seat.row] = [];
            }
            seatGroups[seat.row].push(seat);
        });

        // 按行渲染（10行，每行20个座位：6 | 过道 | 8 | 过道 | 6）
        for (let row = 1; row <= 10; row++) {
            const seatsInRow = seatGroups[row] || [];
            // 确保每行有20个座位（补全空座位）
            while (seatsInRow.length < 20) {
                seatsInRow.push({ seat_num: `${row}-${seatsInRow.length+1}`, status: 0, user_id: '' });
            }

            // 为每一行创建独立的座位网格容器
            const seatsGrid = document.createElement('div');
            seatsGrid.className = 'seats-grid';
            seatsGridWrapper.appendChild(seatsGrid);

            // 遍历当前行的座位，在指定位置插入过道
            let pairWrapper = null;
            for (let i = 0; i < seatsInRow.length; i++) {
                const seat = seatsInRow[i];
                const seatEl = document.createElement('div');

                seatEl.className = `seat ${seat.status === 1 ? 'locked' : ''}`;

                // 创建 SVG 座位图标
                const isLocked = seat.status === 1;
                seatEl.innerHTML = `
                  <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
                    <defs>
                      <linearGradient id="grayGradient" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" style="stop-color:#4a5568;stop-opacity:1" />
                        <stop offset="100%" style="stop-color:#2d3748;stop-opacity:1" />
                      </linearGradient>
                      <linearGradient id="grayGradientLight" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" style="stop-color:#718096;stop-opacity:1" />
                        <stop offset="100%" style="stop-color:#4a5568;stop-opacity:1" />
                      </linearGradient>
                      <linearGradient id="yellowGradient" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" style="stop-color:#00d4ff;stop-opacity:1" />
                        <stop offset="100%" style="stop-color:#0099ff;stop-opacity:1" />
                      </linearGradient>
                      <linearGradient id="yellowGradientLight" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" style="stop-color:#67e8f9;stop-opacity:1" />
                        <stop offset="100%" style="stop-color:#22d3ee;stop-opacity:1" />
                      </linearGradient>
                    </defs>

                    <ellipse class="seat-glow" cx="50" cy="50" rx="42" ry="45" />
                    <g class="seat-star">
                      <circle cx="50" cy="8" r="3" />
                      <circle cx="35" cy="12" r="2" />
                      <circle cx="65" cy="12" r="2" />
                    </g>
                    <rect class="seat-border" x="9" y="4" width="82" height="87" rx="9" ry="9"/>
                    <rect class="seat-back" x="10" y="5" width="80" height="35" rx="8" ry="8"/>
                    <rect class="seat-cushion" x="10" y="42" width="80" height="40" rx="5" ry="5"/>
                    <rect class="seat-leg" x="15" y="84" width="8" height="10" rx="2" ry="2"/>
                    <rect class="seat-leg" x="77" y="84" width="8" height="10" rx="2" ry="2"/>
                    <text class="seat-text" x="50" y="62">${
                      seat.status === 1 && seat.user_name
                        ? seat.user_name
                        : seat.seat_num
                    }</text>
                  </svg>
                `;

                // 两两分组：偶数位创建新容器，奇数位添加到当前容器
                if (i % 2 === 0) {
                    pairWrapper = document.createElement('div');
                    pairWrapper.className = 'seat-pair';
                    pairWrapper.appendChild(seatEl);
                    seatsGrid.appendChild(pairWrapper);
                } else {
                    if (pairWrapper) {
                        pairWrapper.appendChild(seatEl);
                    }
                }

                // 在第6个座位后插入第一个过道（在第3个pair后）
                if (i === 5) {
                    const aisle = document.createElement('div');
                    aisle.className = 'aisle';
                    seatsGrid.appendChild(aisle);
                }
                // 在第14个座位后插入第二个过道（在第7个pair后）
                if (i === 13) {
                    const aisle = document.createElement('div');
                    aisle.className = 'aisle';
                    seatsGrid.appendChild(aisle);
                }
            }
        }
    } catch (err) {
        showMessage(`加载座位失败：${err.message}`, false);
    }
}

// 自动刷新定时器
let autoRefreshTimer = null;

// 页面加载时
window.onload = async function() {
    console.log('========== 年会签到页面开始加载 ==========');
    console.log('当前时间:', new Date().toLocaleString());

    // 渲染座位
    loadSeats();

    // 启动自动刷新（每 30 秒刷新一次）
    startAutoRefresh();

    console.log('========== 年会签到页面加载完成 ==========');
};

// 启动自动刷新
function startAutoRefresh() {
    // 清除已存在的定时器
    if (autoRefreshTimer) {
        clearInterval(autoRefreshTimer);
    }

    // 每 30 秒刷新一次座位数据
    autoRefreshTimer = setInterval(() => {
        console.log('自动刷新座位数据...');
        loadSeats();
    }, 30000); // 30 秒 = 30000 毫秒

    console.log('已启动自动刷新，间隔 30 秒');
}

// 停止自动刷新
function stopAutoRefresh() {
    if (autoRefreshTimer) {
        clearInterval(autoRefreshTimer);
        autoRefreshTimer = null;
        console.log('已停止自动刷新');
    }
}
