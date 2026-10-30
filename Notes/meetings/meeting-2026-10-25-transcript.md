# Meeting transcript — 25 October 2026

- Recording: `meeting_01.mp4`, Tencent Meeting folder `2026-10-25 13.50.20 Started by Herman Ny 132838653`.
- Duration: approximately 02:01:17.
- Transcribed: 30 October 2026, using local GPU-accelerated Whisper turbo (English).
- Scope: meeting evidence for the implementation-planning worksheet, EIE-44 / EIE-50.
- Status: unedited machine transcript, pending human review. Speaker labels are omitted because the sample labels were unreliable. Timestamps refer to the original recording.
- Names, technical terms, punctuation, short responses and simultaneous speech may contain errors. Paragraphs group transcription segments and do not identify individual speakers. Processing used ten-minute sections, so wording near section boundaries may need review.
- This transcript records conversation; it does not by itself establish approved requirements or team sign-off. See the separate meeting summary for a reviewable synthesis.

## 00:00:00–00:10:00

**[00:00:00–00:00:08]**

and i okay hello everyone okay let's start

**[00:00:12–00:00:13]**

2026.

**[00:00:16–00:00:19]**

i i'm sorry i don't have the to write here a

**[00:00:23–00:00:30]**

yeah yeah yeah but like i don't have the keyboard so i'm writing it without the i don't know how to do that with the norwegian keyboard

**[00:00:35–00:01:16]**

oh wait i can't even hear if he joins yeah still wants uh oh yeah so basically uh i've started like i've initialized the repo so now we have a notes folder and a project folder so inside the project folder we'll put like all of the code basically and inside the notes this is where i keep this uh document it looks like this but if you open it with like notion or obsidian it will have the better formatting and i also have the kickoff plan which is uh the plan that javid made with the with claude we have

**[00:01:16–00:02:00]** — Low-confidence transcription; check audio.

the original pdf document which you can open and just like a short uh readme which lists which files are here um so what we have to decide on is basically the scope and the architecture of the the program bottoms that's basically that we have to try to pick this up and come to the example of we will know if we have Doing One stood in front of our team tin berling under our team facility is

**[00:02:00–00:02:44]**

And then D is the shared layer. So that's basically what connects all of these separate components together. That's what I will do. And also like the Docker implementation, stuff like that, since I have some limited, but some experience with Docker. See here. So I think we could like maybe if some, yeah, you have pen and paper here, we could like illustrate the flow that the user will take. So I assume you've all like have an idea of how the project works. It will be like, basically you have a login screen.

**[00:02:44–00:03:12]**

I think that would be the first flow. And then you either log in as like a student, a teacher, or a repair service technician. And depending on which one you log in as, do you need a pen? Yeah. Absolutely. Depending on who your log in as you'll have different capabilities. So the students, they can book a seat. And the teachers can book the classrooms. Spin the handle.

**[00:03:17–00:03:34]** — Low-confidence transcription; check audio.

So the students can book seats. The teachers can book classrooms. And seats maybe? ر

**[00:03:51–00:03:53]**

I don't know if that's necessary.

**[00:03:57–00:04:39]**

Yeah. The repair technician, they can view and manage service tickets, basically. That's how I think it will work. We'll fill this out later. Translate this later. Yeah. Yeah. We can. Writing perfectly. Since we're recording it, we can transcribe it to make the AI extract some information here. Separate required scope, team additions, and additional conversational agent task. Have you guys read about that? What the conversational agent task is? I think it's just the same thing.

**[00:04:39–00:05:21]**

That's the functionality of our project. But you are talking with an agent. So I think it's just like an MCP. Definitely need to be like, oh, yeah, hey, I need to reserve this room for this date. Is that going to be, is that a required? It's an optional. It's an optional. And it's like a moment. Okay. Yeah. So we can get a better grade if we do that. That's pretty easy. I have experience with that. So we can do that. So basically, we'll just make like a simple MCP that can interact with the database directly. Based on who's logged in.

**[00:05:24–00:06:08]**

To not remove. To shrink scope. This was one of the perfect professors. The detail. Are you here now, I'm on? Yeah. From the beginning. Yeah. Yeah. Perfect. We're also recording it. So we'll make a transcript after the meeting. Okay. Thank you. Yeah. Sorry. Like I'm in Minhan. So I was not able to make it in time. That's why. Yeah. No worries. So we're just like defining the scope and the architecture here now. So let's see here. We'll go over to the ownership and decision records. We've made like a switch. Yeah. Yeah. You can continue.

**[00:06:08–00:06:53]** — Low-confidence transcription; check audio.

I'm just watching the meeting. Yeah. So we all agree on the different parts that we've delegated here. Yeah. Yeah. Yeah. I think we just keep it here. So for the development stack and the deployment, I have suggested that we can use Python and Fast API. Okay. It's pretty easy compared to like using other languages. I don't know what you have more experience with, but also like ChatGPT and Claude, it's really good with Python and it's not that good with all the other languages. I don't know what you have to do. Yeah. I think it's pretty easy. I don't know what you have to do. I don't know what you have to do. I don't know what you have to do. Yeah. I think it's pretty easy.

**[00:06:53–00:07:36]** — Low-confidence transcription; check audio.

I don't know what you have to do. I don't know what you have to do. Yeah. Yeah, I can post a sidebar here. Okay. Excellent. I can post a sidebar here. Okay. Can I make it bigger? Reading mode maybe? Oh, that didn't really help. It's okay. It's okay. Yeah, sorry about that. Yeah, so I think what we need to agree on is like which data is owned by which module.

**[00:07:37–00:08:22]**

So if we go back to the kickoff here, we'll have to because the study seat reservation and the classroom booking will be really linked together. So I'm a bit unsure like we should probably define like do you reserve a seat in the classroom or do you reserve a seat in like a separate reading hall or both? I think both will be better, right? Because it will be like an extra feature that we will be demonstrating. Yeah, but what if like a classroom has one seat booked? Can then a teacher reserve the

**[00:08:24–00:09:05]**

whole classroom and kick the student out or how do we solve that issue? Yeah, because like the teacher should have priority. Like if we take an example from like how my school did it, you could book like a study seat in like a reading hall or you could book like a group study room. And if you booked the whole study room, then you couldn't book like seats inside the study room. So you had to book either the whole room or book seats in a separate reading hall. And it was of course much easier to get a seat than to get a

**[00:09:05–00:09:33]**

classroom. But I don't know. Right. Should. Yeah. But I think maybe like allowing study seat reservations is I think we have to like think about this a bit. I don't know what the does anyone have if you can bring up the document like the assignment brief dot en. That's the translated version of the...

**[00:09:36–00:09:40]**

Yeah. See here. Does it define that anywhere?

**[00:09:44–00:10:07]**

Does it say like we need to... It's complicated because if the teacher... No, if that person was a student...

## 00:10:00–00:20:00

**[00:10:00–00:10:25]**

state this, the reservation, then how to give this priority is based on which, it's based on what the priority is like in the book in itself or is that okay, there's, like you said, I'm just going to get out of here. I have the priority now. Maybe we need to define what priority is.

**[00:10:30–00:10:52]** — Low-confidence transcription; check audio.

Okay. Okay. Okay. Okay.

**[00:11:00–00:11:18]**

Yeah. So basically, it explicitly states that if you book a classroom, you can't book a seat there, but it doesn't say what happens in the reverse. So we need to decide what happens in that case.

**[00:11:48–00:12:31]**

So we need to like note of that. But the easiest one is just make it unbookable if a single seat is taken. Yeah. How about we do it this way? Like, for example, different classrooms have different number of seats, right? For example, a classroom has 50 seats and at the same time, a classroom has 100 seats. Yeah. So how about we make a algorithm, we make a system that if the almost 50% of the seats are booked, then that classroom cannot be booked by a teacher. Yeah. And if 50% seats are not booked, and then the classroom is still open to be able to booked by a teacher. What do you think about that?

**[00:12:31–00:13:15]**

I think that's a good compromise. And this ratio can be changed. So we could set it as like a value. Like a percent is 50%, 30%, something like that. So that's a good plan. And also, we can add one more thing that is, for example, some student has booked some seats in a classroom, but as the classroom was not full with 50%, 50% of the seat capacity. So eventually a teacher has booked that classroom, right? Yeah. So what happens with the bookings of those students? So they get transferred to a nearby classroom that has vacancies for them. What do you think?

**[00:13:15–00:13:57]**

Yeah, I think that's a good plan. Like move the bookings to like a equivalent classroom. Yeah, and they get notified about that. That your classroom booking has been changed to this classroom. So this will be, Natalia, you will implement this. Of course, we will all help each other. But yeah, that's good here. Let's see. Is there any other things like this that we can think about? This representative system, they is a must that they must be shared by students and teachers? Yes. Is it a must?

**[00:13:57–00:14:32]**

Yes, because the plan explicitly states that if a teacher has booked a room, you can't book seats in that room. So if it was two separate systems that they wouldn't have formulated it like that. So it's probably like these things that he will grade us on like how we solve these issues. Let's see here.

**[00:14:36–00:15:14]** — Low-confidence transcription; check audio.

Yeah. Yeah. That's kind of, the last thing. That's the question. Oh, yeah. Okay. Yeah, this is this. OK, right. That's the question. What's the question? I think we already did that. You agreed on that? I have a few questions regarding my part, that repair to get part. Yeah. So from my understanding, the repaired part is something like there are some issues in the classroom or some table or chairs needs to be fixed. chairs needs to be fixed yeah so a technician will be appointed by a student or by the teacher and then the repairman will come and fix that issue is am i correct on this one uh so i think

**[00:15:14–00:15:56]**

it will be almost like a jira system so i think maybe the teachers will be the ones that send the tickets we can add like uh the ability for students to do it as well but like the projector is broken or this chair is broken and then the system will automatically delegate the task to the appropriate technician i think we will have different roles such as like uh i don't know like a handyman electrician or a furniture repairman something like that yeah yeah yeah so i think we'll have maybe like two or three roles and then the teacher says like uh they they choose like the

**[00:15:56–00:16:35]**

category of the issue like electric uh uh this wall socket does not work and then like they can we can have fields like we just steal it straight from jira like uh when did this incident start uh what was the severity of the incident and it can prioritize the prioritize the issue the problem needs to be fixed right yeah yeah so so the teacher can put like low priority medium priority and high priority but i think like if we're gonna give students the ability to uh uh to make tickets it should like probably be

**[00:16:35–00:17:17]**

treated differently than a teacher making the the tickets um like why is that like why do you think like it matters uh because like um if if a student makes a ticket uh it should probably be treated lower priority than if a teacher makes it because the teacher like that affects their like teaching ability so if a student is like oh uh this chair is uncomfortable high priority and then it automatically gets prioritized over like oh the projector is okay yeah got it yeah yeah yeah like you wouldn't need a pool yeah but

**[00:17:17–00:17:58]**

from who that's the thing because now we have three roles we have defined that we have uh teachers students and repair technicians but do we also need like a system administrator or something like that because if we have a system admin then they could be the ones that are approving you but i think we can maybe make it like simpler we shouldn't like over complicate things unnecessarily so maybe we just uh have two roles for the tickets uh like teacher tickets and student tickets and the uh teacher tickets just have a higher priority i guess the lowest teacher priority would be still higher than

**[00:17:58–00:18:36]**

the highest student priority yeah we can allow s students high medium low and teacher high medium low and the technicians always pick the teacher once first until that's empty and then they do the student tickets because imagine if a school has 50 teachers and 400 students then there will be there will be like so many tickets from the students compared to tickets from the from the teachers i think that's a good way to solve that like easily maybe also a filter that makes the uh demands from students and demands from teachers go to different channels in a way that it's easy for them to find because sometimes

**[00:18:37–00:19:16]**

for example should it have a limit of number of demands from students because as you said the number is bigger even though i think like it's it's fine to just keep it like it is because i think the the repair technician we will only design like the the board like how it looks for the for the technician right so they will have a ui and they will have like their tasks and that will be like separate on their dashboard like these are the teacher ones these are the students ones uh there's a list okay this is high demand and it's like and the high demand and and from the

**[00:19:17–00:19:59]**

yeah should we have like the the the technician can uh pick their own tickets or do they get delegated to them they will judge if it's wrong or considered priority i mean um i i have a suggestion here uh that is since considering that most of the technicians or the repairman who will be fixing the issues assuming that everyone might not have a laptop so how about we create both a web version and a mobile app version for the interface that the technician will see so we we also need to like decide if this system is going to be like a website at all because i thought we might

## 00:20:00–00:30:00

**[00:20:00–00:20:39]**

just do it like a mini app like yeah it's all all mobile but like the mini apps you can open them on desktop too so i'm guessing i think in that case the mini program will be a better option yeah it will reduce the workload yeah i think we should like keep this uh as simple as possible so we'll just do it as a mini app okay i think mini program will be better mini program yeah yeah but does anyone have to like have you used the mini programs or made the mini programs before yeah i have experience of uh it's it's easy not not too complicated we just need an

**[00:20:39–00:21:20]**

uh wechat id like official id and i think we can get it very easily so we can just deploy whatever technologies we need in the mini program what is like the does it use typescript what does it use to like render the front end yeah like what what uh what's the language of the front end is it just html and uh java typescript or javascript or what is it like i'm curious they use a language called wx and wx sml something like this

**[00:21:20–00:21:59]**

wx that is like we uh we chat x markup language something like this okay yeah but it's easy like yeah i can say but for building the mini programs yeah i suggest to use uh to write the course using deep seek because the codes for uh mini programs is written better by deep sea compared to chat gpt your cloud i know it sounds weird yeah but from my experience i have seen the deep seek writes better code for mini programs okay yeah that's a that's a good call for the for the front end yeah because deep seek is chinese yeah that's why they have better understanding how the chinese

**[00:21:59–00:22:41]**

stuffs work that makes sense like if you want to take the responsibility for like the basic uh like front end as well uh since you have some experience with it would that be okay yeah surely like i will try to add my suggestion and see how we can make things work yeah sounds good yeah uh but for uh for the backend services the python and the fast api with the alibaba cloud running the the docker container that's also fine right we don't need to use like proprietary languages for the for the backends do we no no i don't think so okay that's good then we'll just keep uh then it's mainly the

**[00:22:41–00:23:12]**

front end that's affected by the mini program it's just the way we deploy it uh so that's that's that's all fine we could also probably use like html in a browser to test like a very simple um styled front end and then we can deploy it over to the mini program with like styling and everything later yeah let's i'll put it in the kickoff here i'll also say plus oh oh

**[00:23:20–00:23:38]**

so i'll just uh give you like the you you you own this task but it doesn't mean that uh only you will work on it of course you just hear the check language just to remind you want to check the language yeah just you know like each one of the regulations yeah

**[00:23:44–00:24:09]**

uh then we've specified the languages mainly and we have specified the scope of the repair technician and the interaction between the classrooms and the seat bookings uh there's probably some more um interactions that we we should think about let's see

**[00:24:13–00:24:58]**

yeah i think here like m1 reservations department owned rooms are limited to that the school department students bookings use all our units with a configurable four hour maximum room associated codes are displayed daily reminders occur if not yeah yeah this is uh basically how the room booking worked in my previous university so you can only book for four hours and if you haven't checked in within 15 minutes then it becomes available again and what will they will be any sort of rating after the student or the teacher reduces the room in a sense okay did you identify an issue how was it or something like that we didn't have that we we just

**[00:24:58–00:25:40]**

had to like go to it if there was an issue i think okay i think system yeah i don't think we will include that in the scope okay i'll add like uh 15 minutes intervals so it'll only operate in 15 minutes intervals since it's in china we don't need to like care about daylight savings so we'll just not include any uh consideration for that question you can answer yeah question who can book so any student without a ban and the departments are completely restricted

**[00:25:42–00:26:25]**

to the students of the obvious departments like uh because it's gonna be the classrooms do you think like the that the student can only book seats in like certain classrooms based on their department because in my school we didn't even have that like now we're going above like a real deployed system in scope i think we should like minimize our scope as much as possible so i think like unless that's uh unless that's like specified in the the task i think we just have like students have one role and teachers have one role and teachers can book uh like rooms that students can't book for instance like there's some some rooms that are unbookable by this

**[00:26:25–00:27:09]**

it is it is in the room yeah apartment-owned study rooms are open only to students from that time and then we'll uh we'll have to include that features booking window up to three days ahead yeah uh as you said four hours yeah it's gonna be four hours daily uh so what we had uh in my school is that you can only have one active reservation at a time or that we need to decide that how many reservations can you have active at one time just one but one per day or one in per user can i book monday tuesday wednesday thursday

**[00:27:09–00:27:45]**

friday saturday sunday four hours one per day okay well but yeah so i can book every single day because we had a limit on that because some students would just book like the whole year if there's no limit oh right so you need to put a limit on that i said you can only book up to three days ahead yeah but like if there's stuff available you can just book uh today and then tomorrow and then 10 days uh or like we should have one limit for the students which can be like one week ahead or three

**[00:27:45–00:28:21]**

days ahead and then the teachers have no limit yeah one booking per day first student teachers have no limits uh maximum book three days ahead is that what we said yeah so for example if a student is to book one hour in the morning

**[00:28:24–00:28:59]**

but we said one booking per day so that's not possible so yeah that's that's too bad yeah and then they can stand there it looks like one hour that's so stupid well let's say you have two classes and then he has nine between these classes so it's reserved and then after that class you also have two hours yeah maximum time is four hours their reservation yeah maximum is four hours and it's uh in 15 minute intervals for you what you do uh that the student can

**[00:29:00–00:29:42]**

um only reserve up to four hours i only have one like one active reservation at the time so for example he wouldn't be able to reserve two rooms at the same time for the same night for example two hours and two hours which would total up to four hours but that what if someone booked later and then he wants another room it's just it does i think like it makes it way more complicated and it doesn't like provide any benefit for the students like what if i booked two hours in the morning and then another student has booked the same seat and the same room like uh after that so i can't book the same room later in the day because it's taken by another student and i also count to a different room because

**[00:29:42–00:30:09]** — Low-confidence transcription; check audio.

that's like the policy isn't that what you said so so you can book any room you can book like three separate room in one day right but all one hour bookings uh yeah like the the rule is that you can't have more than four hours of you

## 00:30:00–00:40:00

**[00:30:00–00:30:38]**

reservation per day yeah and you can do whatever rooms he wants yeah but not concurrent rooms so you can't uh reserve two rooms at the same time because you wouldn't be able to yeah yeah yeah in both of these so you would just reserve one room and then uh if if if there are any groups available then you can reserve a second time yeah one hour and 30 minutes and then if also the any slots are available you can also use that because i feel like restricting students to only one reservation per day would make them uh reserve only for four hours just in case yeah

**[00:30:38–00:31:21]**

and then that would be too inefficient yeah but if they yeah that's true uh let's see here we should probably note down what we said here like uh since this is your because you did seat reservations or room reservations which one is yours since m1 study seat yeah okay study seats right and since the teachers have no limits then or they can't book yeah they should be able to book because what if they want one room for them and one room for the ta

**[00:31:21–00:32:05]**

yeah yeah so they can book two rooms simultaneously and so they say it's easy for the teachers it's we just give them whatever yeah but the students need to have some strict regulations let's see so i i've written down 15 minute intervals i'm not sure about that because there might be meeting for example i suppose i think that's true for a ta because maybe the ta because we don't student you have tas or teachers that's the easiest way to fix that when i was a ta in my school they changed my role in the system to teachers i no longer had print limits i could book rooms as long as i wanted i got the employee discount in

**[00:32:05–00:32:46]**

the canteen so because you are hired by the school so you are an employee of the school he is a teacher yeah they're both a teacher and a student you can have multiple roles but in this case wouldn't it still make sense to me to give the teacher that he can reserve two room two seats because would one would be reserved for the team that if the ta has a role as a teacher okay i think it's just like don't make the life of the teacher hard but like yeah of course he can reserve the seat but will they reserve the seat i don't think so why would

**[00:32:46–00:33:26]**

they need to know i think you need this you need the student role to reserve seat so tas they can both do both teacher bookings and student bookings but teachers can only do teacher bookings and the the teachers can like ask him book seats teachers can't book seats can't tas can or whites that's a good point if a ta has a classroom reservation can they also book a seat in like a separate building at the same time then we need to like put originally like we have to think about this edge cases yeah yeah that's

**[00:33:26–00:33:40]**

fine booking window active booking limit cancellation and early leave rules yeah cancellation i don't think you need to

**[00:33:44–00:34:21]**

if you like if there's five minutes till your reservation and you cancel it then you still get to that because it's like only five minutes left it's not really appropriate for you to cancel last minute i think it's good that because are we gonna have students or teachers both check in and check out okay because like what if a teacher forgets to check out and then a student like 10 students go book seat and they all come and disturb the education in my school teachers didn't have to check in at all only

**[00:34:21–00:35:03]**

students don't have to check in at all the room book so uh i would assume because then we need like a qr code or like an online map for every single seat if they're going to check in and out of their seat i feel like this makes more sense for like rooms but um for suits or like a suit you need to at least check in so you define a time and since we have such a strict time limit students probably will sit out their time and they won't like abuse it because

**[00:35:03–00:35:47]**

then they can't cook later yeah so uh we'll say that every seat has like a qr code where you go into the app and you press the seat that you sit on and within 15 minutes of getting there then you like confirm i'm here but then we don't have a check out function because people like will people actually remember to check out i feel like yeah since if we have four hour limit don't wanna yeah but do they get their time back if they check out maybe they check out an hour early should they get the time back so i should just always book three hours or four hours and that is off apparently we'll stay here for 15 minutes and cancel it i'm gonna do booking immediately the same day what if the students

**[00:35:47–00:36:31]**

for example i still have three hours and just say that would never have something to do yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah yeah we should encourage people to make it available for other people to use stuff if like the system i shouldn't forget to check out and then most users are trying to make a check-in again other discoverers would automatically cancel the people who want to maybe see this yeah but what if they like they booked it for three hours and then they just left and they didn't get a new room

**[00:36:31–00:36:51]**

they just did something else yeah i think i think the responsibility of checking out should be so i really have responsibility yeah i think we we can have it so that uh if you check out you get your time back if not it automatically checks you out after your time limit because you did it let's do that

**[00:36:55–00:37:37]** — Low-confidence transcription; check audio.

check in and check out i'll put it in like double slash so we know it's like a comment students get their time limit back if they check you guys you agree yeah yeah just keep you need it today or you can get it on top of i would like today because i asked him for help to do the jingle and i i i'm the my

**[00:37:38–00:38:12]**

classmates in the lab i he asked me what do you have i said i just had me supposed to be in one hdmi because i needed that longer to come after that one to the back and i said okay then he he said we didn't check like one uh was that usb for other four because we i said what can i do how can i still have you need something like this with the hdmi yeah usb and then hdmi normal usb or usb

**[00:38:12–00:38:47]**

c sorry usb c or usb a c or a this one's a this one's a that doesn't exist oh here here but no that doesn't think about the usb hdmi usb a to hdmi that's not a thing to like a thing that can accept i've never heard of that yeah that's in the people that they don't have the hdmi so they talk about it yeah but let's see usb c is also display port and fire

**[00:38:47–00:39:24]**

wire okay but let's we can check it later let's let's focus on the on the task at hand uh we need to also agree on the repair things because what if can i like a repair be at the same time as a class is held no maybe not but what if one student is in the classroom does that mean the repairman cannot fix the projector if a repair ticket is filed should the room become unbookable

**[00:39:26–00:39:59]**

no why not because how do you know when the impairment is going to fix it if what if he doesn't touch that ticket for two days then the room is not going to be able to yeah but then then we're going to have situations where either the teacher books it and then her lesson gets cancelled because the repairman is coming or the repairman can never come because the room is booked all the time how do we solve that well the classes are held 24 000 yeah but like in uh

## 00:40:00–00:50:00

**[00:40:00–00:40:43]**

for instance in our uh the the repair plan only works from eight to four probably yeah in our universe and then they probably need to like have a way to prevent teachers from being in the classroom at the same time we need to decide does the teachers over like who has the priority teachers or repairmen teachers then repairman that's okay but it i think it depends on the issue as well like if the ventilation is broken i think the repair should try critical yeah if the repair is critical okay i think we should write right uh since uh i'm not since you have the

**[00:40:43–00:41:21]**

repair i think you should take a note and you should uh write that if uh like in the jira ticket uh the teacher can mark the room as like unusable until repair then it gets removed from it that should be like an option in the tickets but it can also just be like minor inconvenience repair on the socket yeah and then you and you are going to see in the system oh this room can be booked because there was one subject yeah but if it's like exposed electrical wires that's like a different thing so i think it's just a priority if it's critical priority then

**[00:41:21–00:42:00]**

and the repairman needs to do this work as fast as possible yeah it's not a very critical problem yeah that's fine i don't know so they're looking in yeah i agree that the um the teachers won't be there 24 7 but students plus teachers will be there 24 7 most likely like if there's a room and it's a small like if it's limited spaces then there will either be classes or students sitting there and working so when the repairman comes should all the

**[00:42:00–00:42:40]**

students be kicked out or should they be able to be there so if it's a fully cramped room you can't fix it like if it's 50 seats and there's 50 students in there how is he gonna fix the like the 80 that's over three of the uh tables how do you do the or maybe we just like have him like say leave to them but they say i booked it implemented for example there is a problem yeah this problem okay there is a problem then they receive the notification is there first is the requirement team only designed for these sort of impairments or

**[00:42:40–00:43:22]**

they are designed for second the moment they receive the problem and if it's and if it's from a teacher yeah we would it be immediately done and then it would then the room would be uh so it depends if a teacher uh marks uh the room has like uh repair ticket uh like critical and then it's like in parentheses room will become unavailable then uh it will be removed if it's like any other grades it will not become unavailable so

**[00:43:24–00:44:07]**

because i was wondering what would make the program if you want to solve the problem in it immediately like they have a bunch of other tickets yeah so they have a backlog so we need a way to like prioritize the backlog based on uh the priority because like certain times there will be more tickets than employees able to fix it so there will be they have to like prioritize the things that make the rooms unbookable and then do the things that are like make it very inconvenient and then like the just uh all the paint is peeling on the wall and then it's like this chair is uncomfortable buy new chairs place from the student with low priority for sure

**[00:44:07–00:44:48]**

what is your parents working out because what if as you said it's something we're able to pay for this then this job would it be taking while the classes are going yeah they can while there are i think we have different hours for the different repairmen we just define that we can say like uh ac technician eight to four painter four to eight uh general maintenance uh nine to five yeah for instance we different yes we should probably make a make a document of that it also will be

**[00:44:48–00:45:31]**

it depends on the color for example it would mean that we stored one day yeah yeah right so this would be done like friday yeah and there's also another thing the cleaning room we didn't think about it maybe yeah but that's not a part of the thing that that happens after the university is closed every day so i think we say the door's shut at eight for instance there is a difference there might to be like a lot of yes depends on how critical it is so who would be okay this room is open even though

**[00:45:31–00:46:10]**

there is there is there is the requirements as well they saw they finished the ticket the market has done but the home is not good yeah the home is like especially waiting i'll see if we even need to like think about like see tickets like this because now it's good that we're talking about this now because if we do this during development then we'll like have a lot of scope creep so we have to like limit as much as possible so the assignment doesn't specify

**[00:46:10–00:46:54]**

different types of repair staff or their working hours it's only required reporting dispatch repair status timeout escalation acceptance and evaluation what the do we need to like have someone accept if the repair has been done right yeah the teacher does that yeah but then i think we should not include like different types of repair staff at all that's like okay yeah that's that scope creep when we when we already have to have like a system to evaluate if the repair was done correctly then it's very unnecessary to add like oh we have the ac technician and stuff like that uh yeah so uh we have a generic repair staff

**[00:46:54–00:47:38]**

role um and we won't define the hours we'll just have like uh during opening hours basically so the person who demanded the impairment would receive a notification from the system okay it's done and also the system itself would that that's because for example there is a background ongoing right yeah as a user you will be like okay you can't preserve this because it's so then it would just become available so we have notifications to the system itself it's available just this and for the person who demanded it to be okay it's done

**[00:47:38–00:47:50]**

and then it would not be necessary we need need that's okay this repairment was very well

**[00:47:54–00:48:38]** — Low-confidence transcription; check audio.

so that's yeah i think the person who reports the fault uh they have their ticket in their app like is there and and they have to approve it or not approve it and if like uh they don't approve it within 30 days then it just gets auto approved or something like that so that the ticket disappears yeah yeah 30 yeah seven days yeah and because we cannot make the system dependent on there's approval otherwise it might be available yeah yeah it's true no the room is gonna be available but it's not available but if the kitchen comes this is the same okay

**[00:48:52–00:49:36]**

yeah yeah hello can you hear me yeah we can hear you yeah i'm middle of the road in the road that's why yeah yeah yeah no worries yeah what you're saying uh so basically for the repair we'll have one generic repair roll and then the teacher or if we decide that students can also make tickets the has to accept the repair or decline it within seven days if not it's auto accepted okay so uh that's basically it i'll make a document that uh uh i have like uh i have a suggestion like a small suggestion uh since this is like a school software uh

**[00:49:36–00:49:59]**

when trying to add features we should also uh keep in mind that like uh we should all also try to keep the uh software or the website as simple as possible because yeah either ways if we have too many features the teachers or the technicians might face it like uh you know uh trying too difficult to use too difficult to operate yeah

## 00:50:00–01:00:00

**[00:50:00–00:50:41]**

like if we ask the teachers too many questions why do you want to schedule this repair blah blah blah like that this kind of question the teachers might get irritated and also the technicians yeah the students might feel it okay but the technicians and the teachers they might don't take too many features as normal yeah i think we'll basically have uh like a description of the problem title and then we'll have like three different uh uh priorities either it's like uh crucial room cannot be used uh high or low so these are the ones the teachers have to fill in

**[00:50:41–00:51:26]**

like uh other than that i don't think it will be necessary to have any any more requirements okay and uh one more suggestion that is in china to be specific in china most of the repair works or the any fixes that needs to be done uh done are mostly done in weekends like sunday and saturdays right yeah so for sundays and saturdays the repairmen or the technicians should get the priority for example if a repairman has visited the site to fix some kind of issues and if he sees that there's too many students in the class i think he should have the authority to tell the students that uh if it's possible for them to move to a different class then they should move to a different class

**[00:51:26–00:52:11]**

because they are going to fix this classroom yeah only for weekends uh for saturdays and sundays because in china i've seen that most of the repair jobs are done on saturdays and sundays that class is uh for the rest of the days but for the rest of the days it will work as usual yeah uh how about this like how we can uh maybe use uh like implement this as a rule or like a system yeah okay we could definitely do that uh i think we should maybe uh maybe we can do uh either ways uh when the repair jobs where uh are scheduled yeah if a class of a repair job uh so on saturdays and sundays that classroom will not be shown as uh as a booking option to the students

**[00:52:11–00:52:55]**

or the teachers that was what we were talking about earlier but it i think it depends on what type of repair it is because like if if there's three students that have uh booked a room should the repair not be able to uh commence should like the bookings of the students and the teachers make the repair not possible like because the repair also has to be scheduled right yeah so if if a room is booked by students or a teacher should the repair not be able to be done that day i think for this we can uh it depends on the repair job if the repairman uh i think the repairman should

**[00:52:55–00:53:36]**

have the authority for this one if he thinks that uh the students can still stay in the class and he can also finish his job i think uh he should have the option to select that yeah maybe that maybe the repairman can like uh start the job he can start the job uh like while keeping the students there or he can uh start the job and kick everyone out like he can have the authority to do that so if it's like he needs to uh like remove asbestos from the wall then he can kick everyone out but if he just needs to like fix the electrical socket in the back corner he can like he can do it while there are people in

**[00:53:36–00:54:10]**

the classroom uh yeah we can i think we can do this uh like this way yeah we can have like a umbrella like a amber message popping up saying like are you sure you want to like work in progress or some kind of work is in progress in this classroom yeah yeah yeah yeah yeah yeah yeah yeah yeah there technicians can uh override student and teacher bookings

**[00:54:15–00:54:58]**

uh also another thing uh in china like most of the repair jobs are done in the early morning like uh 8 a.m or 9 a.m in the morning the repairments usually come and fix everything they needs to fix yeah so uh maybe for those for the specific hours also we can uh we can take down the class for one or two hours and then after those specific hours we can yeah okay well like when i start with the development process i will see like what kind of features i can improvise yeah yeah i think uh it's just good that

**[00:54:58–00:55:19]**

we uh decide as much of this early as possible so we don't get like a bunch of scope creep and then uh the project just balloons in size because we want to make it like as simple as possible while still uh hitting all the requirements and being a good implementation okay okay yeah

**[00:55:25–00:56:03]**

i think like the main like grading criteria for this is like that you will check like how we have handled these different decisions uh so it's like because if we just used ai and gave it a document it would make like a lot of really weird decisions yeah so i think that's like the main main thing i don't think he cares too much about like if we did yeah if uh it's like the perfect front end and uh like nice animations or anything like that yeah yeah he also mentioned that like he will also see how we used ai to make the whole thing yeah

**[00:56:04–00:56:28]**

so that's that's why i've like already made like a agent.md file so we will have to like update that with all the requirements that we have uh decided in this meeting uh so that every time you guys use your ai agent make sure it's pointed to the folder that contains the agent.md and is instructed to read it every time so that it knows like all the all the context

**[00:56:37–00:56:43]** — Low-confidence transcription; check audio.

if we choose our students try to secret dinner it looks like a record for volume

**[00:57:06–00:57:07]** — Low-confidence transcription; check audio.

yes

**[00:57:11–00:57:34]** — Low-confidence transcription; check audio.

they will be alerted that it it's under repair while open to the game maybe yeah yeah

**[00:57:39–00:57:52]** — Low-confidence transcription; check audio.

accessibility vision i call webook and then webook system temperature last time yeah

**[00:57:57–00:58:38]**

yeah no you don't so uh analyzing the students maybe if we need to are we going to do the qr stuff we could do it with location because if if you booked a seat yeah and then you went to the same building that you had to do it with location yeah instead of looking at it we could do it with location because if if you booked a seat yeah and then you went to the same building that you booked a seat yeah then

**[00:58:38–00:59:18]**

nine percent chance that you are the co-op table owned seat yeah if you're not in the same building then it's gonna be like okay you are yeah and then you can't like uh check in at home for your friend or speaker exactly if you do the qr's they can just take a picture of the qr's yeah but you could do like they have to take a picture of the qr and they check the location a lot of chinese uh stores do that so annoying i want to like order food uh in the restaurant before i arrive while my friend is there and just say oh you're not close okay uh

**[00:59:18–01:00:01]** — Low-confidence transcription; check audio.

so now we've basically defined the repair system and we've mostly defined the room system what about the seat booking system and like what the student i think we need to define the student role uh the teacher role and the repair role because now uh and we need to have to find this seat booking that's what's basically remaining for this meeting so yeah yeah yeah because because you don't have much yeah so we don't have much students and by the way i

## 01:00:00–01:10:00

**[01:00:00–01:00:30]**

the penalty is pretty good three no shows in 30 days results in a week man yeah and if uh and then the ticketing system that you pick for this uh type of requests so that the admin can remove the ban

**[01:00:33–01:01:16]**

and regarding the cancellation for example if you haven't checked in yeah uh and it's been uh 15 minutes past the room is going to cancel automatically and you also have to have some time because you didn't check in and you didn't notify that you're not going to come so if if you notify the system that you are not going to be able to come yeah no can because that's what we're encouraging people to do but if you decide to ignore that then the system automatically

**[01:01:18–01:01:58]**

has to remove your reservation because you didn't show up yeah then you have to get some kind of penalty i think the penalty is for not checking in that it just like still counts your hours while removing the booking what do you think so that's too harsh no i think that's good yeah yeah so if you make a booking and you don't show up to it then it'll just treat it as if you used your booking but it makes it available to other students yeah it's like it will basically be impossible to like enforce checking out but you will have the benefit that you can make another booking if you check out early so that will like reward good behavior and it won't like punish people for like just forgetting to check

**[01:01:58–01:02:10]**

out but checking in will be like mandatory because yeah if you book one and you check in and you sit there the whole time and leave on time without checking out you shouldn't be like punished for that

**[01:02:17–01:03:01]**

i think that's pretty good um uh the checking window probably uh yeah 10 minutes before yeah i think the whole system will work in 15 minute intervals maybe but you can start checking in 15 minutes what what we have to think about what we do if uh there's a booking before you and you check in 15 minutes early there's still people in there can you check in like you just go up to his seat and scan the qr code and then you know there it's not necessary for you to check in before only like within 50 yeah but you you have 15 minutes from the start of the booking to check in

**[01:03:01–01:03:44]**

yeah yeah that's good um i have a question uh one more question regarding the repair thing yeah um so once the repairman has fixed uh or has fixed the repaired the stuff yeah so it'll send a dispatch message right like the issue has been solved yeah so is there like any kind of notification that will be sent for example a teacher has reported a repair issue yeah so with the teacher receives some kind of notification that uh some uh repairman has already fixed the issue yes so so the teacher has to uh has to approve or deny the repair so if they have like said oh the projector is broken they'll make

**[01:03:44–01:04:17]**

a ticket about that they will go to the repair technician they will go and fix it and they'll like send a message back saying oh this is issue has been resolved and then it will start a timer for seven days and if the teacher uh hasn't responded to it within seven days it will be automatically marked as like yeah this repair was good uh and if they they can uh say it's good before that or they can say no it's not good and then the repair will go back and they will have to like do it again basically yeah understood yeah okay

**[01:04:17–01:04:51]**

yeah so let's see here it says that uh there's a required whole hour units inside the assignments

**[01:04:59–01:05:43]** — Low-confidence transcription; check audio.

reservation use of our units with a maximum of four hours per situation okay and then we'll change it so you can check in within 15 minutes but it's only hours you can't book for one and a half hour and you have to start your booking on the whole hour or what about can you start from like uh 13 30 to 14 30 is that a valid booking it's one hour yeah yeah sure okay but so that system will be within 15 minute intervals but the you can only make reservations that are at least one hour or two hours three hours or four hours yeah yeah yeah yeah yeah yeah

**[01:05:43–01:05:45]** — Low-confidence transcription; check audio.

yeah

**[01:05:53–01:06:10]** — Low-confidence transcription; check audio.

oh okay look study explaining show a dynamic room associated code or qr code each day weekend yeah

**[01:06:18–01:07:01]** — Low-confidence transcription; check audio.

yeah for the booking part like will the students have an option which allows them to book for their friends no no okay that's complicated yeah access feature yeah yeah it's uh i think we'll just drop that oh yeah i reserved four hours a day and then for my friend four hours yeah eight hours my friend wants to know

**[01:07:09–01:07:11]**

no it's qr code scanning with wechat

**[01:07:14–01:07:31]**

yeah we will make like an actual wechat app so you will go into the wechat and then like uh for instance when when you charge your bike you go in here and you press here and you scan the qr code well you basically steal this whole uh system so then just scan it yeah with this one

**[01:07:36–01:08:18]** — Low-confidence transcription; check audio.

okay so now we have the seats booking documents the repair requirements here okay calendar days versus rolling 72 hours i think uh so are we going to use uh like calendar days so you can't book like from uh midnight or like

**[01:08:18–01:09:02]**

11 30 to one o'clock that's impossible if you use calendar days then you need two separate bookings or do we have rolling windows of time that means you can book like in any integer as long as it's four hours so i can do from monday to tuesday or from tuesday to wednesday and it's like it's a rolling window the university closed so uh probably not like in in my previous university i can book like 24 hours a day in the like the reading hall like in the exam period it all sucked if like the university closed at that 12. that's that's how it was in my university they just uh when we're sitting

**[01:09:02–01:09:43]**

and studying it was like 10 30 and the security accomplished and they're like oh guys we're closing in 30 minutes you need to leave so we have to go and also what about the four-hour limit if we don't use calendar days can i book eight hours continuously if i book it at night between uh between sure tuesday and wednesday then it means that on wednesday yeah but then every midnight will be like because everyone's doing like are you sure that people are gonna be in university in the exam period i think so yeah definitely especially in in the exam period like the reading hall is completely full and it's impossible to get a seat and everyone will abuse the system

**[01:09:43–01:10:01]**

that's why i think like a rolling 72 hours where you can have four hour booking or like a rolling 24 hours what do you think of that it's kind of like for instance if you want to get a shengen visa you can be in shengen maximum you

## 01:10:00–01:20:00

**[01:10:00–01:10:34]**

three months within the last nine months I think it is or something like that so you can do like one month there one month there one month in there and the window like rolls with the calendar instead of it being like you can be three months in 2026 three months in 2027 etc etc so what do you think which one is better I think the rolling one is better because then it like feels uh better in the system that's like you make your four-hour reservation uh and it's like within the displayed

**[01:10:34–01:11:16]**

time you can make another 24. I think for some reason for example uh I reserved on Wednesday yeah at eight yeah I decided to study late and then the next morning I'm like oh I'm feeling really good yeah but it goes like at eight in the morning yeah but with the rolling with the reserved because I would have to wait 24 hours to pass and then reserve I think that four hours per day is really strict I think you should be able to have uh two bookings with four hours per day or something because then that would solve it indirectly with the problem without having to like implement some

**[01:11:16–01:11:57]**

crazy ass exception handling what does the assignment say is it's four hours per day no it says four hours per reservation mm so there is a maximum because I think like two or three reservations per students at the same time like you can hold two or three reservations and you can maximum make a reservation seven days ahead of time or something like that okay and then of course teachers have no restrictions uh update to include students can hold should we take two or three

**[01:11:57–01:12:41]**

two reservations yeah from the 24 hours that you have eight hours of sleep you can reserve the whole day oh because then we come back to what we discussed earlier uh you can hold two reservations per day or you can hold like a maximum amount of reservations within uh uh a period because uh we said you could have uh what did we say before like we said you can have uh one reservation per day yeah we said that we can for maximum offset yeah for within seven days or three days what did we say three yeah what if I propose we

**[01:12:41–01:13:17]**

uh we said that we can change it to you can hold three reservations per account within the medical within seven days it's also yeah or it's like you can have uh all your reservations back to back if you want but then you can't get a new reservation uh you can only hold three reservations at once for instance so if you if you can do this exactly the same as you could before one reservation per day within three days but you can also do one reservation on monday night one on tuesday morning and one on friday so should we

**[01:13:17–01:14:01]**

i think that's how for flexibility yeah because like the it will solve a lot of these like exceptions it will make it like people can abuse it by like doing three reservations back to back but they can't do three reservations back to back the whole week they can only do that once and then uh it resets when when does it reset when the uh what when they finish the reservation then it resets yeah yeah

**[01:14:01–01:14:45]**

yeah i'm just thinking if there's like a simpler way we can do it like if you have like a maximum reservations per account when they like finish one reservation they can make a new one immediately is that like that bad what's the like the risk of doing that like that makes it so you

**[01:14:45–01:15:18]**

could in theory have a booking every day but you can't make the booking uh ahead of time that's like the what it solves basically so if one account can only hold three bookings simultaneously and they can maximum make the reservation seven days ahead of today how's that sound with no rolling with no no nothing the second you finish a booking or check out you can make a new booking and then we just like remove the but yeah then we lose the like the penalty thing though

**[01:15:18–01:15:59]**

it's difficult sometimes we need also to think in the way chinese would think china yeah that's for time to work and say oh would it would there be anyone studying at midnight yeah and they would like be yeah they would book from like 11 to 8 next morning this isn't an issue like i don't think yeah obviously some students are going to do the let's say 10 of the students are down to do something like that then exam period and i think in other days it's going to be like only one person yeah but only

**[01:15:59–01:16:41]**

exactly okay let's say even 20 yeah but still you you have so much classrooms that it wouldn't just be an issue if they do a back-to-back but that's the thing this system needs to be scalable it needs to be like fair for like the smallest possible contender and it needs to work for like a full-size university so like for instance yeah the cafeteria has so many seats but i still struggle every single day to find a place to sit so it's like um i think we need to be careful and like make sure it's not like this system sucks for small system it only works when there's like plenty and you won't even need reservations right because the only thing this is trying to fix is like oh i can't find a seat so i can make a

**[01:16:41–01:17:21]**

reservation but if there was so many seats that i didn't even need to make a reservation then why are we even developing this app right so yeah so i think we just need to like decide on this this is like a pretty crucial uh thing like the amount of reservations for students how we're going to penalize like misuse and no show and encourage people to like check out if they're not sitting there anymore uh i would like to ask a question here like are we talking about uh bookings of classroom or like bookings of seat in the midnight because we have no restrictions and no regulations on the teacher

**[01:17:21–01:18:01]**

because they're employed by university their boss will take like a talk with them if they abuse so we are talking about the seat booking by the students right yes in the midnight right no all the time but like we need we have like edge cases such as like uh do we uh count a rolling window of time or do we do calendar days because if we do calendar days then you open up for students being able to do like back to back bookings because it's technically two different days right because the system says or the the it says you can only make a four hour booking but if i can make a four hour booking before midnight and then a four

**[01:18:01–01:18:42]**

hour booking after midnight that's like defeats the point that's uh then we were no longer in compliance with the assignment requirements which say you can only make a four hour booking but then you can also yeah can we can we book seats in the midnight yes so in uh at least in my last school you could yeah but in china i think the teaching buildings are not open in the midnight i make really i don't i actually don't know how they do it here but yeah because like during my bachelor's years when i was in situ one yeah uh so the stuff was like this like after 11 the teaching buildings

**[01:18:42–01:19:20]**

the libraries everything is closed if you want to study they they will move you out of the teaching building or the library where can you study them in your in your dorm oh yeah because yeah yeah annette i'm sure uh uh if i'm not wrong you graduated from shanghai jihadong right yeah so it's the same i think in shanghai jihadong also like after 11 the teaching buildings and the libraries are closed yeah yeah so i think open at uh my university through his university they would close at midnight even in

**[01:19:20–01:19:53]**

the exam period yeah yeah yeah sometimes six yeah for my for my university they used to open at six am in the morning and close at 11 pm in the night yeah there were some places besides i don't remember exactly but there were some places besides the university but students could access and if you go out there you can look at some light zone there are always some students for example i'm not the level

**[01:19:53–01:20:07]**

yeah if there is a i'm not sure about the time because these days i was there

## 01:20:00–01:30:00

**[01:20:00–01:20:43]**

Yes. Yeah, no, the lab is, like, not really a part of that. Yeah, the lab works under the professor's decision. If the professor allows to keep the lab open, then they have to keep the lab open. So I think, like, because I asked Judge GPT now, it said that it has rooms that are open at midnight. So I think then we need to design a system so it can work with this issue. And then we can have the faculty can set the opening hours, but the system needs to be robust enough to handle these, like, edge cases, because then it can't be, like, used

**[01:20:43–01:21:22]**

if they have 24-hour study spaces, for instance. Like, imagine it's a super small school. It's always packed, and the students ask the faculty, hey, can you keep it open at midnight before our exam? They say yes, and they try on the system. Like, let's abuse them. Yeah. Yeah, I think that's a better... To do that. Basically, transform this into a test, and then we establish a small deadline for us, like, three days, just saying, and then we upload some suggestions from dashboard. Yeah. Yeah, so what I'm doing now is I'm making, like, a document for each task here.

**[01:21:22–01:21:37]**

So what we just need to agree on is how many reservations a student can hold, if they can hold, like, a maximum per day, or per week, or per month, and how we will publish them.

**[01:21:41–01:22:25]**

We could do it, like, pretty easy. We'll just say students can hold one reservation within a rolling 24 hours. I think we should make it two. Two reservations? Yeah. Yeah, I think. Because during the exam period, students usually study, like, eight to ten hours. Yeah. So what about, like, you cannot make two reservations back-to-back. You need at least one hour space between reservations. How about that? I think that's up to you. Like, it's not very, like, we don't have to be very strict with that. Like, as soon as one reservation ends, I think maybe the students can book another one. What about, like, because if they can only hold two reservations,

**[01:22:25–01:23:09]**

then you can't do what we talked about earlier, one hour in the morning, one hour in the afternoon, and one hour at night. Will you just say, fuck that, you're not allowed to do that? Because otherwise, some guys probably will be going to book, like, now you have eight hours, right? One, two, three, four, five, six, seven, eight, with one hour spaces, and he just hopes that no one books the one hour in between, because who's going to book one hour, right? That's going to be, like, a way to amuse the system. But should we just say, like, two bookings per day? Yeah. But in different sessions? Yeah. Okay. Yeah. Two bookings per day, maximum of four hours each, right? Yeah. Yeah. In different sessions. Morning, one in morning, one in evening. Like that.

**[01:23:10–01:23:27]**

Per day, maximum four hours each. Per rolling 24 hours, with maximum four hours each of things.

**[01:23:34–01:24:16]**

But if we had to think about it more critically, what if, for example, me and Harman, so after my session, you will book another session for me, and I will book another session for you. And I will continue in my spot, and you will continue in my spot. And in this way, like, we can still continue to have the booking for eight hours. So that's, like, definitely a way you can get around it. But it's, like, the effort required to get around it is more than it would be if the system just lets you abuse it from the start. So I think, like,

**[01:24:16–01:24:50]** — Low-confidence transcription; check audio.

yeah. Sorry. Because I assume... Can you hear the hallway very well from inside the room? No, it's okay. Walk around. Yeah. It's the jabroni floor. Yeah. People don't know the pits. It's not... There's no sun. It's not night or anything. That's why. Yeah. Yeah. It's what the seat is supposed to be for. Let's see here. Um...

**[01:24:50–01:25:23]** — Low-confidence transcription; check audio.

Mm-hmm. and let's see here

**[01:25:23–01:26:01]** — Low-confidence transcription; check audio.

okay so we can make the repair thing simpler because the assignment specifically says that when a room is under repair it all the seats always become unavailable okay

**[01:26:21–01:27:02]** — Low-confidence transcription; check audio.

okay okay yeah okay their time goes away but when we have only one reservation it means that they wouldn't be able to use the reservations for the whole day but now we have two reservations so if you didn't show up to one reservation you still can have the second reservation so now we need to add another

**[01:27:02–01:27:47]**

if you didn't check out you wouldn't be able to use your second so the benefit is that the rolling hour is shorter so imagine you book from 12 to 2 one day and then you book from 4 to 5. if you check out early yeah that's kind of difficult because now we have specified it by the like the amount of bookings not the amount of hours because if uh in the first case it was pretty easy that oh it's only you have only four hours if you not you don't if you don't check out your hours disappear

**[01:27:47–01:28:32]** — Low-confidence transcription; check audio.

yeah but here you still will have four additional hours yeah even if you didn't care about your first reservation yeah so in this case it's either we apply a penalty if you didn't check out uh if you didn't check out yeah and then we have to make that check out yeah yeah if you won't check out, in the one reservation scenario, if you won't check out, then it's kind of on you and your time just wastes away. But here, you don't have to waste your time. You can just not care about it.

**[01:28:34–01:28:51]**

Yeah. Yeah. And with the wall, you can just do it every day. You'll see a bunch of seats that are reserved.

**[01:28:58–01:29:09]**

Yeah, it's difficult. I think that's what the assignment is about, seeing how it will solve this and we can come up with an elegant solution. We can ask you a chat person question.

**[01:29:16–01:30:01]**

And are we going to have any kind of like AI chat board in the system? Yes. The students will ask, like a book a classroom for me, like for tomorrow, 3pm. Yeah, we will have that. Or that's like the optional extra part if we want to get a good grades. Yeah. Okay. So the teachers can also access it, right? Yeah. So we were thinking like for the teachers and for the students, maybe for the repair technicians as well. I don't know. But the repair technicians will be using to filter the tech, uh, work issues or work reports or something like that. I mean, what, what will be the use case by the technicians? For the AI, I think. Yeah. For the AI. For the AI.

## 01:30:00–01:40:00

**[01:30:00–01:30:40]**

the AI, yeah? Yeah, maybe there's not really any use case. Yeah. And also considering the technicians will be very busy with their schedule, they might also don't want to use any of this. Yeah. Because like in China, I have seen that the repairments of the technicians are always in a very rude mode. Yeah. They don't want to use this stuff. They just want to simply finish the task as soon as they can and leave the place. Yeah. Yeah. So they want things that is very simple, not too complicated. Yeah. Yeah. I think it's very simple. I think they will just

**[01:30:40–01:31:04]**

have a list of the issues and they can press it and schedule it. We just send them the details of the work that needs to be done. That's all. And they will come and fix everything. That's it. Yeah. They don't prefer extra hassle, extra features. That's what from my understanding in China. Yeah. Yeah.

**[01:31:14–01:31:14]**

Oh. Oh.

**[01:31:23–01:32:05]** — Low-confidence transcription; check audio.

And the mini program will be bilingual, right? Yeah. Like we'll have English and Chinese. Yeah. Okay. And day mode and night mode? Yeah, follow system default if that's possible in WeChat. But I have never seen that feature in Minipogram. We need to see if that's possible. Yeah, maybe we just have like a button with the sun and the moon.

**[01:32:05–01:32:49]**

Okay, we need to also record a violation. So the task specifies that it needs to record violations. So we could use those violations as a punishment. So if you get three violations within 30 days, then you are banned from booking seats for a week or something like that. We could also have it like if you violate, it's first like you're banned for 24 hours, then seven days cool down. Yeah, yeah. And then like one month cool down, 14 days cool down. Yeah, yeah.

**[01:32:50–01:33:35]**

What kind of violations? How do we figure out the violations? So if you make a booking and you don't show up to it, that's a violation. But how can you find if the student has shown up or not? They scan a QR code. Oh, sorry, sorry. I forgot about that. Yeah, okay. Okay, this is like this can be one and then. But like not checking out, that's like really strict to record a violation for that. So I think we only record violations for like not checking in for a booking. Yeah. But what about, because we no longer have an incentive to check out early.

**[01:33:36–01:34:19]**

What about physical? Make the limit of hours. Yeah. But if we don't have the checkout option, for example, another student has not made a booking for their specific seat. So the student might choose to still sit down and use that seat. Yeah. So we must have the checkout option, checkout QR code scan. Press the button. Just check out. He doesn't need to re-scan QR code. What if he forgets to check out? In the case where we have two reservations, then it's a no problem for him. Yeah.

**[01:34:19–01:35:03]**

Because he can just reserve another reservation, make another reservation. But if we make an hour limit, then he's going to be thinking, oh, I'm losing my hours. Yeah. But what about the problem where like, you have limited reservations, or you can have eight reservations per day, then you have an eight hour limit. No, no, no. We have the reservation limit and the reservation limit and the hour limit. Two active bookings and a maximum of eight hours within a rolling window. Yeah. Yeah. Yeah. That sounds good. Because then you won't be able to use 16 hours.

**[01:35:05–01:35:12]**

Because if we do it with calendar days, you can do like two reservations and then two reservations on the next day.

**[01:35:20–01:35:30]** — Low-confidence transcription; check audio.

Okay. Two bookings per student, maximum of two hours.

**[01:35:33–01:35:41]** — Low-confidence transcription; check audio.

With per rolling 24 hours. Maximum eight hours.

**[01:35:47–01:36:11]** — Low-confidence transcription; check audio.

They always have to ask you. Yeah. So we're saying two active reservations, right? Not two available. Yeah. Two active reservations. Was eight.

**[01:36:15–01:37:00]** — Low-confidence transcription; check audio.

With all our durations, a remaining allowance of 45 minutes cannot fund another booking. So since the requirements is it needs to count it in four hours, if you have 45 minutes left, then that's just no reason to check out. Yeah. Yeah. So that will have to be drop back. But do they get 45 minutes of like time, but they just can't make a booking with it? So if they make like 45 minutes and then they check out for another booking and they have 15 minutes, now they can make it. Yeah. Yeah. that's fine.

**[01:37:17–01:37:19]** — Low-confidence transcription; check audio.

Yeah. That's, I think that's good.

**[01:37:26–01:37:40]**

so uh we need to make that a rolling window count in 15 minute intervals and not only that but not from the booking time but from the use time use time

**[01:37:45–01:38:08]**

um if we have the rolling window 24 hours right yeah so it's going like this yeah yeah and if the person made the reservation here eight hours reservation here right so after eight hours he'll already make another new reservation because eight hours passed yeah so we need to make it they can hold two bookings so that's fine right

**[01:38:13–01:38:54]**

yeah but so no matter the time of day they can always have two active bookings at a time yeah yeah i know but uh so let's say this is the uh eight hour thing yeah that we have uh reservation and this is the 24 hour item so it starts like this and then this goes this passes and you can already make another eight hour because they're the path so we need to make it so like this so it goes like this and only when this passes you get it yeah i see what you mean because if if we do it like this and then rolling with those cups he just he just make another reservation and

**[01:38:54–01:39:31]**

then it goes that is that is fine though because like you can only do that if there are available seats like today or tomorrow you can't or if we have seven days before that that's not possible to do but a person can just make a script and constantly find new seats so he's going to be like oh okay let me because this is china yeah so a person like some it guy is going to go i'm just going to make a script to find available seats and then you have 24 hours for me and then i'm just going to go to the application and see oh okay this is my seat a reserved seat right now yeah

**[01:39:38–01:40:04]** — Low-confidence transcription; check audio.

let me see is just gonna pass uh uh uh

## 01:40:00–01:50:00

**[01:40:00–01:40:37]**

so for the rolling hours it says like if you make a booking from 8 to 12 and then 12 to 16 uh at 16 uh you don't have any more hours so you can't make a new booking exactly that's how we need yeah so i think that's the was the intended plan so at nine the next day that's when you get your first hour back from the rolling window time yeah so you booked from 8 to 12 on monday

**[01:40:38–01:40:58]**

on tuesday at nine in the morning you have one hour to make a booking okay so you always have two bookings you could have made but you've run out of hours right yeah that's one that one's good okay

**[01:41:05–01:41:33]**

the punishment are just not checking out it's not even a punishment it's just a mark on your record i don't think we even need to implement any punishment but we couldn't do it we could have the cool down yeah because for example what about physical that's outside the scope yeah

**[01:41:38–01:42:21]**

should we do within a seven hour period or within a 30 day period because you can't have like just the marks forever right or you can have the marks forever but the punishment shouldn't be like forever like after a certain the marks is statue of limitations right yeah you can make it so that that mark is on your account for 30 days yeah if you make that if you get that mark three times in the rolling of that should we do third rolling windows for that as well we're gonna make it so difficult for ourselves oh yeah then we can just make the counter yeah the rolling window is better though it is better yeah but it's harder three mark it's not gonna be too difficult three marks

**[01:42:22–01:43:03]**

within a 30 day or holding window they cannot make another looking for how long a week for seven days yeah but what if they get managed to get three more marks then it's 14 days yeah yeah we can do 37 14 within the same 30 days yeah okay who's responsible for designing this system yeah i i i will try to do it if it works isn't there any chance they would be punished for a whole semester

**[01:43:03–01:43:41]**

yeah no not a whole semester like 30 30 days cooldown will be the most we'll just steal like valves uh system i guess they'll get a how what is it seven days 14 days 14 days it's usually uh well it's like 30 minutes three hours 24 hours three days week 14 days we will be okay so it's three six nine because i think with this is the nine is the maximum possible marks you can

**[01:43:41–01:44:20]**

get within a 30 day window okay so we need to make uh a document for room cooking and for uh

**[01:44:20–01:45:00]** — Low-confidence transcription; check audio.

um um yeah we'll speed run a little bit because uh we should get started and then we can have another meeting um when is our class we should set a goal we should set a goal for thursday yeah

**[01:45:00–01:45:10]**

for whole room bookings who may apply only teachers yeah yeah what limits should room bookings have

**[01:45:13–01:45:55]**

what limits should room bookings have advanced window maximum duration and approval timeout no limits for teachers today to for share decision have you agreed on the technology stack login method and shared layer ownership so the stack will be python and my head is right what do i say for the database

**[01:45:56–01:46:07]**

postgres john what's that name yes yeah we'll have postgres uh open api was there a fast date

**[01:46:11–01:46:53]**

it looks like a test what about the login and like the verification i think that's after we figure out what we chat yeah do you know that time one like what's login options we have with wechat for the system yeah like can we just use the users like wechat profile like use a token login yeah we can use the wechat id id also or we can also have own id and password login also we can do it just like you you can just log in with student number and password should we just do that yeah yeah we can do that yeah

**[01:46:53–01:47:32]**

um and you can bind your wechat so future logins are easier maybe um yeah yeah we can do that uh future logins um but for the mini program uh like as i have mentioned earlier uh we might need some help from a chinese

**[01:47:32–01:48:17]**

person with his id because otherwise we will not be able to launch the mini program we will only be able to see the mini program for the development uh site like we did has their own like android studio kind of thing yeah so if we don't have that wechat id so we will not be able to publish the mini program you need a mainland id to publish a mini program uh i'm not sure like uh during my bachelor's a chinese friend of mine helped me with that yeah so he set up the whole thing for me like the id so i'm not sure which kind of id he used to enable the thing for me yeah as far as i'm concerned as far as i know he uses uh the national id card to do something

**[01:48:19–01:48:54]**

yeah maybe maybe we can ask the ta regarding this yeah we can probably ask them or ask any of our chinese friends if we are okay with it yeah we should have had a chinese person on our group this is yeah yeah yeah i think that's not a big issue i think we can simply figure it out like any of the classmates also can help us with this yeah yeah

**[01:48:54–01:49:35]**

uh so i think we've like decided on the most basic stuff here so what we'll do now is i'll make each of us a task that we need to complete before thursday and then we will have another meeting on thursday does that sound good yeah okay okay yeah so and also regarding the overleaf as i mentioned our university doesn't have an overleaf service for us so i think we have to manage it by ourselves

**[01:49:36–01:49:51]**

yeah and we can uh we can buy overleaf for for a very cheap price from taobao yeah i found out about that two or three rmb so i think it's enough for us yeah you can get cheap subscriptions from taobao yes

**[01:49:56–01:49:56]**

please

## 01:50:00–02:00:00

**[01:50:00–01:50:31]**

Thank you. Do you speak Brazil?

**[01:50:35–01:51:19]**

Again? Portugal was first because they colonized Brazil. The Portuguese also colonized Macau and a bunch of other countries. And then they fell off their great period. But the Portuguese people are so different. Yeah. But you can't really say that Americans are like the British, even though the British colonized America. It's a very different culture. John, who's going to be a little bit of a language? Besides Portuguese, German is the most spoken word. Huh? Yes.

**[01:51:20–01:51:45]** — Low-confidence transcription; check audio.

And he can only learn Portuguese. Italian, then Italian. But besides of this movement, it's not that good. When culture is pain, you have... I think I'm going to go to the two. We went down to the deeper.

**[01:51:51–01:52:33]** — Low-confidence transcription; check audio.

Because they were... Stunning. Because of the trip. Basically, I have a disease. Or so. I think... I feel cute. I feel cute. Whatever. I feel like looking for this, I feel beautiful. Yeah. Okay. Portuguese sounds so... Especially if you were in Christ... It sounds so different in Spanish. Or Mexican. It's hard to know how that выглядит. The cool accent. Say! Seriously?

**[01:52:35–01:52:38]** — Low-confidence transcription; check audio.

Mehratanshana

**[01:52:58–01:53:42]** — Low-confidence transcription; check audio.

Love that Everyone wants to be like here. Harvan, have we discussed everything today? No, we haven't discussed everything, but we have gotten further. So now I'm just gonna assign a task for each of us that we will bring to the meeting. And then after the next meeting on Thursday, I think we can start developing because when we have defined, so we agree on all the stuff, then we can basically just work independently. I think we only need like one meeting. So for today, I think everything is done, right? What we have planned to do today, basically everything is done, but there's still like some stuff we need to define and then agree on. Okay, yeah, that's okay.

**[01:53:42–01:54:27]** — Low-confidence transcription; check audio.

So like, can I leave the meeting? I have some tasks to attend, that's why. Yeah, no worries. Okay, thank you everyone. Okay, have a good day. Bye-bye. Bye-bye. Yeah, okay. I'm not a power. I'm not a power. I'm not a power. I don't know. Like she's the, and he, wow. He's also really. Yeah. He's really, he, they, he did that movie called, a couple of things. This is. Cherish. He. Oh. This movie. Oh.

**[01:54:27–01:55:06]** — Low-confidence transcription; check audio.

The. The. The. The. The. The. The. The. Isn't. This. Is. Is. Is. Is. Is. Is. Is. Is. Pretty talented. This way is really the spirit. Who's his name. It's.

**[01:55:06–01:55:48]** — Low-confidence transcription; check audio.

He dated her, but he cheated. She was very beautiful. We revealed that stereotype is horrible.

**[01:55:48–01:56:33]** — Low-confidence transcription; check audio.

Especially after Gisele Brinkley. She's a top top top model. And like... You see her name is only Gisele. You can see how fucking famous... Maybe you know her. She's like the... When you talk about fashion, her name... She likes the reference. And during that time, like in the seven years ago... She... Her stereotype was the... The standards. You need to...

**[01:56:33–01:57:18]**

She's like the... She's like the... Oh my god. She's like the... Oh my god. She's like the... Oh my god. She's like the... She's like the... She's like the... Yeah. She dated Leonardo DiCaprio. DiCaprio. That's what I'm talking about. It's so... Italian name? DiCaprio. DiCaprio. It's so... That's what I'm talking about. You see how... It's the... Italian name? DiCaprio. DiCaprio. He's... His... his... His... Oh really? DiCaprio is one of the... How do you say... DiCaprio? Di? DiCaprio. You... In the rap it's like... DiCaprio. Is this? DiCaprio. You... In the rap it's like... DiCaprio is easy. DiCaprio.

**[01:57:18–01:57:38]**

DiCaprio. It's... It's pretty like... Right. Right. Right. During this time... It was everyone's crush. With... Strange... Backstreet boys. She... She... Did you know? I stopped... Did they date?

**[01:57:44–01:57:54]** — Low-confidence transcription; check audio.

That was like... Olympic sheep. Sorry... Hey... Sorry... YourTS. Now we have... Sorry...

**[01:58:13–01:58:58]** — Low-confidence transcription; check audio.

One last ... of... Russian Javid Javid Javid Javid My name is different than all of the languages In English it's Javid It's soft Javid In Russian it's Javid Javid And in Azerbaijan it's Tzavid Tzavid In Portuguese it would say Javid Javid Yeah that's what my mom calls me Javid Javid Kermel would be here Because we are used to it But is your name Javid No No

**[01:58:58–01:59:42]**

It's actually Heidemal Oh really? Yeah with the rolling R Heidemal Heidemal You can say the right R Most people can't Heidemal My girlfriend can't say this R And most English people can't roll their R So it's Herman in English Herman Yeah but both of your languages have the role So it makes sense But like A lot of languages don't have the rolling R Some language Like where my mom comes from They don't say R They say R With like in your throat So They say like Yeah so actually my name is Haman That's what she named me

**[01:59:42–01:59:46]**

But my dad is from Oslo So he's say with the R So it's 50-50

**[01:59:54–02:00:10]** — Low-confidence transcription; check audio.

Okay I will make the linear test now No I am going to be I will solve Let's move

## 02:00:00–02:01:17

**[02:00:00–02:00:02]** — Low-confidence transcription; check audio.

Sure.

**[02:00:10–02:00:12]** — Low-confidence transcription; check audio.

There's something grown there.

**[02:00:17–02:01:00]** — Low-confidence transcription; check audio.

I'm usually earn! Russian names have a lot of sometimes weird short names because Alexander and Alexei you would assume they both come to Alex but Alexander is Sasha and Alexei is Locha so it's really Misha Misha, it's Michael Michael

**[02:01:00–02:01:17]** — Low-confidence transcription; check audio.

in Brazil you say Michael Michael if people say your name in Brazil
