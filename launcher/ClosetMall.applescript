-- Double-click: starts the Closet Mall dashboard (if it isn't running) and opens it in your browser.
set proj to (POSIX path of (path to home folder)) & "vinted-agents"
set url_ to "http://127.0.0.1:5055"
try
	do shell script "curl -s -o /dev/null --max-time 1 " & url_
on error
	do shell script "cd " & quoted form of proj & " && mkdir -p data && nohup .venv/bin/python -m vinted_agents dashboard > data/dashboard.log 2>&1 &"
	repeat 40 times
		try
			do shell script "curl -s -o /dev/null --max-time 1 " & url_
			exit repeat
		end try
		delay 0.5
	end repeat
end try
open location url_
